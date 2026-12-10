"""Status, repair and removal of schedules (004 contracts/cli.md)."""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime

from bazzite_scheduler.cli.output import PROGRAM
from bazzite_scheduler.engine.model import Workflow, format_time
from bazzite_scheduler.host.bridge import HostError
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import unit_sync


def add_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    schedules = commands.add_parser(
        "schedules",
        help="manage schedules, folder watches, and event triggers",
        allow_abbrev=False,
    )
    actions = schedules.add_subparsers(dest="schedule_command", required=True)
    for command, help_text in (
        ("status", "check schedules, folder watches, and event triggers"),
        ("sync", "repair schedules, folder watches, and event triggers"),
        (
            "remove-all",
            "remove schedules, folder watches, and event triggers, keeping workflows",
        ),
    ):
        parser = actions.add_parser(command, help=help_text, allow_abbrev=False)
        parser.add_argument("--json", action="store_true", help="print one JSON object")
        if command == "remove-all":
            parser.add_argument("--yes", action="store_true", help="skip confirmation")


def _fail(message: str, code: int) -> int:
    sys.stderr.write(f"{PROGRAM}: {message}\n")
    return code


def _time(moment: datetime | None) -> str | None:
    return format_time(moment.astimezone()) if moment is not None else None


def _name(name: str) -> str:
    return " ".join(name.replace("\t", " ").splitlines())


def _status(workflows: list[Workflow], *, as_json: bool) -> int:
    report = unit_sync.status_report(workflows)
    rows, orphans, watcher = report.workflows, report.orphans, report.watcher
    names = {workflow.id: workflow.name for workflow in workflows}
    in_sync = not orphans and not any(row.problems for row in rows)
    if as_json:
        extra = (
            {
                "watcher": {
                    "active": watcher.active,
                    "restarts": watcher.restarts,
                    "started": _time(watcher.started),
                }
            }
            if watcher is not None
            else {}
        )
        print(
            json.dumps(
                {
                    "in_sync": in_sync,
                    "workflows": [
                        {
                            "id": row.workflow_id,
                            "name": names[row.workflow_id],
                            "state": row.state.value,
                            "next": _time(row.next),
                            "last": _time(row.last_trigger),
                            "problems": list(row.problems),
                            **({"reason": row.reason} if row.reason else {}),
                        }
                        for row in rows
                    ],
                    "orphans": orphans,
                    **extra,
                },
                ensure_ascii=False,
            )
        )
    else:
        for row in rows:
            state = row.state.value.replace("_", "-")
            if row.state == unit_sync.ScheduleState.NEEDS_REPAIR and row.problems:
                state += ": " + ", ".join(row.problems)
            elif row.reason:
                state += ": " + row.reason
            print(
                f"{row.workflow_id}\t{_name(names[row.workflow_id])}\t{state}\t{_time(row.next) or '-'}"
            )
        for unit in orphans:
            print(f"{unit}\tno workflow")
        if watcher is not None:
            active = "active" if watcher.active else "inactive"
            print(
                f"event watcher\t{active}\trestarts {watcher.restarts}\tstarted {_time(watcher.started) or '-'}"
            )
    return 0 if in_sync else 1


def _print_changes(
    report: unit_sync.ScheduleSyncReport,
    workflows: list[Workflow],
    *,
    as_json: bool,
    removing: bool,
) -> int:
    removed = {
        change.workflow_id
        for change in report.unit_changes
        if change.action == "removed"
    }
    if as_json:
        payload = {
            "changes": [asdict(change) for change in report.unit_changes],
            "errors": [asdict(problem) for problem in report.problems],
        }
        print(
            json.dumps(
                {**payload, "removed": len(removed)} if removing else payload,
                ensure_ascii=False,
            )
        )
    else:
        if removing:
            print(f"Removed {len(removed)} schedules. Workflows are kept.")
        else:
            names = {workflow.id: _name(workflow.name) for workflow in workflows}
            for change in report.unit_changes:
                name = names.get(change.workflow_id)
                if change.action == "written" and name:
                    print(f'Updated "{name}".')
                elif change.action == "removed" and not name:
                    print(f"Removed a schedule with no workflow ({change.unit}).")
                else:
                    print(f"{change.action.capitalize()} {change.unit}.")
            if not report.problems:
                print(
                    "Schedules are in order."
                    if report.unit_changes
                    else "Nothing to repair."
                )
        for problem in report.problems:
            _fail(f"{problem.target}: {problem.message}", 1)
    return 1 if report.problems else 0


def run(args: argparse.Namespace) -> int:
    removing = args.schedule_command == "remove-all"
    if removing and not args.yes:
        if not sys.stdin.isatty():
            return _fail("Use --yes to remove all schedules without a terminal.", 2)
        sys.stderr.write("Remove all schedules? Workflows are kept. [y/N] ")
        sys.stderr.flush()
        if sys.stdin.readline().strip().lower() not in {"y", "yes"}:
            return 0

    store = WorkflowStore()
    try:
        if removing:
            return _print_changes(
                unit_sync.remove_all(store), [], as_json=args.json, removing=True
            )
        workflows = [
            item.workflow for item in store.list() if item.workflow is not None
        ]
        if args.schedule_command == "status":
            return _status(workflows, as_json=args.json)
        return _print_changes(
            unit_sync.sync(workflows), workflows, as_json=args.json, removing=False
        )
    except (HostError, OSError) as error:
        return _fail(str(error), 3 if args.schedule_command == "status" else 1)
