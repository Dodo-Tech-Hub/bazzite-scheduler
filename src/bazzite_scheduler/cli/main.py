"""Command line entry: argument parsing and output only (contracts/cli.md)."""

import argparse
import importlib
import json
import os
import signal
import sys
from collections.abc import Sequence
from pathlib import Path
from threading import Event
from typing import Any, TextIO

from bazzite_scheduler import __version__, triggers
from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.cli import schedules
from bazzite_scheduler.cli.output import (
    PROGRAM,
    PlainPrinter,
    VerbosePrinter,
    format_review,
    json_document,
)
from bazzite_scheduler.engine import notifications
from bazzite_scheduler.engine.hooks import TriggerHooks
from bazzite_scheduler.engine.launch import (
    RunOutcome,
    StopResult,
    check_overrides,
    open_workflow,
    parse_overrides,
    start_run,
)
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ItemList,
    Kind,
    Reason,
    Trigger,
    is_uuid,
)
from bazzite_scheduler.engine.questions import DialogAnswerer, Question
from bazzite_scheduler.engine.review import ReviewSummary
from bazzite_scheduler.engine.runner import RunControl
from bazzite_scheduler.storage.event_state import EVENT_TOKEN
from bazzite_scheduler.storage.workflows import (
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.triggers.desktop_input import DESKTOP_TRIGGERS, files_uri_path
from bazzite_scheduler.triggers.failure_notice import send_run_failed
from bazzite_scheduler.triggers.schedule_run import stop_with_schedule_fallback

EXAMPLES = """\
examples:
  bazzite-scheduler list
  bazzite-scheduler run 6f1c2a8e-3b4d-4c5e-9f00-112233445566 -v
  bazzite-scheduler run ./my-workflow.json --json
"""


def _fail(message: str, code: int) -> int:
    sys.stderr.write(f"{PROGRAM}: {message}\n")
    return code


def _use_color(stream: TextIO) -> bool:
    return stream.isatty() and "NO_COLOR" not in os.environ


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="Run and list Bazzite Scheduler workflows.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version", action="version", version=f"{PROGRAM} {__version__}"
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>")
    run = commands.add_parser(
        "run",
        help="run a workflow",
        description="Run a stored workflow by id, or a workflow file by path.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    run.add_argument("workflow", metavar="<workflow-id|path>")
    run.add_argument(
        "-i",
        dest="inputs",
        action="append",
        default=[],
        metavar="TEXT",
        help="add one text item (repeatable); '-i -' reads stdin, one item per line",
    )
    run.add_argument(
        "-D",
        dest="defines",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help=(
            "set a declared workflow variable for this run only (repeatable). "
            "Values may be visible in the process list: do not pass secrets this way"
        ),
    )
    run.add_argument(
        "-v", "--verbose", action="store_true", help="show progress on stderr"
    )
    run.add_argument(
        "--no-interaction",
        action="store_true",
        help="never ask anything: an untrusted workflow is refused (exit 6)",
    )
    run.add_argument(
        "--json", action="store_true", help="print one JSON document on stdout"
    )
    run.add_argument(
        "--trigger",
        metavar="NAME",
        choices=[t.value for t in Trigger],
        default=Trigger.COMMAND_LINE.value,
        help=(
            "the trigger to record, used by the app's own units and entries "
            f"(default: {Trigger.COMMAND_LINE.value})"
        ),
    )
    run.add_argument(
        "--event",
        metavar="TOKEN",
        help="the pending event token (with --trigger Event)",
    )
    run.add_argument(
        "--check-conditions", action="store_true", help="check workflow run conditions"
    )
    stop = commands.add_parser(
        "stop",
        help="stop the active run of a workflow",
        description="Stop the active run of a workflow in any process and wait for it to end.",
        allow_abbrev=False,
    )
    stop.add_argument("workflow", metavar="<workflow-id>")
    stop.add_argument("--json", action="store_true", help="print one JSON object")
    # Hidden: no `help=`, so they are not listed. Programs the app starts through the bridge.
    commands.add_parser("ask", allow_abbrev=False)
    commands.add_parser("notify", allow_abbrev=False)
    commands.add_parser("watch-events", allow_abbrev=False)
    listing = commands.add_parser(
        "list",
        help="list stored workflows",
        description="List every stored workflow, sorted by name.",
        allow_abbrev=False,
    )
    listing.add_argument("--json", action="store_true", help="print a JSON array")
    schedules.add_parser(commands)
    return parser


def _input_items(args: argparse.Namespace, paths: list[str]) -> ItemList | str:
    """The run's input items, or a usage error message."""
    if paths and args.inputs:
        return "-i cannot be combined with file arguments after --."
    if paths:
        if args.trigger == Trigger.QUICK_ACTION_FILES and paths[0].startswith("file:"):
            try:
                paths = [files_uri_path(uri) for uri in paths]
            except ValueError:
                # Not file items, so the input check refuses them with a record and a notification (FR-032).
                return ItemList.of(Kind.TEXT, paths)
        return ItemList.of(
            Kind.FILE,
            (p if os.path.isabs(p) else os.path.join(os.getcwd(), p) for p in paths),
        )
    if not args.inputs:
        return NO_ITEMS
    if args.inputs.count("-") > 1:
        return "-i - can be used only once."
    values: list[str] = []
    for entry in args.inputs:
        values.extend(sys.stdin.read().splitlines() if entry == "-" else [entry])
    return ItemList.of(Kind.TEXT, values)


def _confirm_review(summary: ReviewSummary) -> bool:
    """Show the summary on stderr and ask on the terminal."""
    sys.stderr.write(format_review(summary))
    sys.stderr.write("Run this workflow? [y/N] ")
    sys.stderr.flush()
    return sys.stdin.readline().strip().lower() in {"y", "yes"}


def _run(args: argparse.Namespace, paths: list[str]) -> int:
    trigger = Trigger(args.trigger)
    if trigger is Trigger.EVENT:
        if not args.event or not EVENT_TOKEN.fullmatch(args.event):
            return _fail("--trigger Event needs --event with a 32-character token.", 2)
    elif args.event is not None:
        return _fail("--event is only for --trigger Event.", 2)
    if args.check_conditions and trigger in {
        Trigger.SCHEDULE,
        Trigger.FOLDER_CHANGE,
        Trigger.EVENT,
    }:
        return _fail(f"--check-conditions cannot be used with {trigger}.", 2)
    factory = triggers.TRIGGER_HOOKS.get(trigger)
    if trigger is Trigger.EVENT and factory is None:
        return _fail(f"event {args.event} was not found; nothing to do.", 0)
    if trigger is Trigger.FOLDER_CHANGE and factory is None:
        return _fail("The folder change could not be processed.", 2)
    items = _input_items(args, paths)
    if isinstance(items, str):
        return _fail(items, 2)
    try:
        overrides = parse_overrides(args.defines)
    except ValueError as error:
        return _fail(str(error), 2)
    registry = load_registry()
    if overrides:
        try:
            workflow = open_workflow(args.workflow, registry)
        except WorkflowNotFound, WorkflowLoadError:
            workflow = None  # start_run reports it (and records it for a stored id)
        if workflow is not None:
            problems = check_overrides(workflow, overrides)
            if problems:
                return _fail(problems[0], 2)
    observers: list[Any] = []
    if args.verbose:
        observers.append(VerbosePrinter(sys.stderr, color=_use_color(sys.stderr)))
    if not args.json:
        observers.append(PlainPrinter(sys.stdout, sys.stderr))
    hooks: TriggerHooks | None = None
    if args.check_conditions:
        from bazzite_scheduler.triggers.event_run import ConditionCheckHooks

        hooks = ConditionCheckHooks()
    elif factory is not None:
        hook_args = (args.event,) if trigger is Trigger.EVENT else ()
        hook_options = (
            {"can_ask": False}
            if args.no_interaction
            and trigger in {Trigger.EVENT, Trigger.SCHEDULE, Trigger.FOLDER_CHANGE}
            else {}
        )
        hooks = factory(*hook_args, **hook_options)
    confirmed = False

    def confirm(summary: ReviewSummary) -> bool:
        nonlocal confirmed
        confirmed = _confirm_review(summary)
        return confirmed

    interactive_review = (
        trigger not in {Trigger.EVENT, Trigger.FOLDER_CHANGE}
        and not args.no_interaction
        and sys.stdin.isatty()
        and sys.stderr.isatty()
    )
    last_folder_run: RunOutcome | None = None
    holder = [RunControl()]
    stopped = False

    def on_signal(*_: object) -> None:
        nonlocal stopped
        stopped = True
        holder[0].stop()

    signals = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    previous = [signal.signal(n, on_signal) for n in signals]
    try:
        while True:
            holder[0] = RunControl()  # a finished control cannot be reused
            call: dict[str, Any] = {
                "trigger": trigger,
                "items": items,
                "overrides": overrides,
                "observers": observers,
                "working_dir": Path.cwd(),
                "control": holder[0],
                "no_interaction": args.no_interaction,
                "answerer": DialogAnswerer(),
            }
            if trigger in DESKTOP_TRIGGERS:
                outcome = _from_desktop(args.workflow, {**call, "registry": registry})
                if isinstance(outcome, int):
                    return outcome
            else:
                outcome = start_run(
                    args.workflow,
                    registry=registry,
                    confirm_review=confirm if interactive_review else None,
                    hooks=hooks,
                    types=triggers.TYPE_RULES,
                    **call,
                )
            if trigger is Trigger.FOLDER_CHANGE and outcome.record is not None:
                last_folder_run = outcome
            if not outcome.again or stopped:
                break
    except (WorkflowNotFound, WorkflowLoadError, PermissionError) as error:
        return _fail(str(error), 3)
    finally:
        for number, handler in zip(signals, previous, strict=True):
            signal.signal(number, handler)
    if confirmed:
        _sync(outcome.record.workflow_id if outcome.record else args.workflow)
    if (
        trigger is Trigger.SCHEDULE
        and (record := outcome.record) is not None
        and record.reason is Reason.NEEDS_REVIEW
    ):
        _notify_schedule_review(record.workflow_id, outcome)
    if outcome.quiet_message is not None:
        sys.stderr.write(f"{PROGRAM}: {outcome.quiet_message}\n")
    if outcome.record is None and last_folder_run is not None:
        outcome = last_folder_run
    if args.json and outcome.record is not None:
        if (
            outcome.record.reason is Reason.CONDITIONS_NOT_MET
            and outcome.record.message
        ):
            sys.stderr.write(f"{PROGRAM}: {outcome.record.message}\n")
        sys.stdout.write(json_document(outcome.record, outcome.output))
    return outcome.exit_code


def _notify_schedule_review(workflow_id: str, outcome: RunOutcome) -> None:
    # Trust is checked before the runner invokes any hook.
    try:
        workflow = WorkflowStore().load(workflow_id)
    except WorkflowLoadError, WorkflowNotFound, OSError:
        return
    if workflow.trigger.notify_on_failure and outcome.record is not None:
        send_run_failed(workflow, outcome.record)


def _missing(error: ModuleNotFoundError) -> bool:
    """Is it a module of the optional UI that is missing (not a bug inside it)?"""
    name = error.name or ""
    return name == "gi" or name.startswith("bazzite_scheduler.ui")


def _from_desktop(ref: str, call: dict[str, Any]) -> RunOutcome | int:
    """Hand a desktop trigger to the UI module (006); exit 3 when this build has none."""
    try:
        module = importlib.import_module("bazzite_scheduler.ui.desktop_run")
    except ModuleNotFoundError as error:
        if not _missing(error):
            raise
        return _fail("Desktop triggers are not available in this build.", 3)
    outcome: RunOutcome = module.run_from_desktop(
        ref, types=triggers.TYPE_RULES, **call
    )
    return outcome


def _sync(workflow_id: str) -> None:
    """After a trust confirmation, bring units and entries up to date at once (R26)."""
    if not triggers.SYNCS or not is_uuid(workflow_id):
        return
    workflows = [s.workflow for s in WorkflowStore().list() if s.workflow]
    for problem in triggers.sync_all(workflows, only=workflow_id):
        sys.stderr.write(f"{PROGRAM}: {problem.target}: {problem.message}\n")


def _hidden(name: str) -> int:
    """`ask` and `notify`: one JSON object on stdin, handled by a lazily imported UI module."""
    try:
        data = json.loads(sys.stdin.read())
    except ValueError:
        return _fail("The input is not valid JSON.", 2)
    if name == "notify":
        try:
            notifications.from_dict(data)
        except ValueError as error:
            return _fail(str(error), 2)
    else:
        try:
            Question.from_dict(data)
        except ValueError as error:
            return _fail(str(error), 2)
    module_name = "ui.ask" if name == "ask" else "ui.notifications"
    try:
        module = importlib.import_module(f"bazzite_scheduler.{module_name}")
    except ModuleNotFoundError as error:
        if not _missing(error):
            raise
        return _fail(f"{name} is not available in this build.", 3)
    code: int = module.run(data)
    return code


def _stop(args: argparse.Namespace) -> int:
    store = WorkflowStore()
    ref = args.workflow
    if not is_uuid(ref) or not store.path(ref).is_file():
        return _fail(f"No workflow with the id {ref}.", 3)
    try:
        name = store.load(ref).name
    except WorkflowLoadError:
        name = ref
    result = stop_with_schedule_fallback(ref)
    if args.json:
        document = {
            "workflow_id": ref,
            "was_running": result is not StopResult.NOT_RUNNING,
            "stopped": result is StopResult.STOPPED,
        }
        sys.stdout.write(json.dumps(document) + "\n")
    match result:
        case StopResult.NOT_RUNNING if not args.json:
            sys.stdout.write(f'"{name}" is not running.\n')
        case StopResult.STOPPED if not args.json:
            sys.stdout.write(f'Stopped the run of "{name}".\n')
        case StopResult.STILL_RUNNING:
            return _fail("The run did not stop in time.", 1)
    return 0


def _list(args: argparse.Namespace) -> int:
    stored = WorkflowStore().list()
    stored.sort(
        key=lambda s: ((s.workflow.name if s.workflow else s.id).casefold(), s.id)
    )
    if args.json:
        rows = [
            {
                "id": s.id,
                "name": s.workflow.name if s.workflow else None,
                "type": s.workflow.type.value if s.workflow else None,
                "trust": s.workflow.trust.value if s.workflow else None,
                "error": s.error,
            }
            for s in stored
        ]
        sys.stdout.write(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
        return 0
    for item in stored:
        if item.workflow is None:
            sys.stdout.write(f"{item.id}\t(cannot be loaded: {item.error})\n")
            continue
        line = f"{item.id}\t{item.workflow.name}\t{item.workflow.type.value}"
        if item.workflow.trust.value == "untrusted":
            line += "\tuntrusted"
        sys.stdout.write(line + "\n")
    return 0


def _watch_events() -> int:
    from bazzite_scheduler.triggers.event_watch import watch

    stop = Event()

    def on_stop(*_: object) -> None:
        stop.set()

    previous = signal.signal(signal.SIGTERM, on_stop)
    try:
        return watch(WorkflowStore(), stop=stop)
    finally:
        signal.signal(signal.SIGTERM, previous)


def main(argv: Sequence[str]) -> int:
    parser = build_parser()
    arguments = list(argv)
    paths: list[str] = []
    if "--" in arguments:  # everything after the first `--` is a file item
        split = arguments.index("--")
        arguments, paths = arguments[:split], arguments[split + 1 :]
    try:
        args = parser.parse_args(arguments)
    except SystemExit as exit_request:
        return exit_request.code if isinstance(exit_request.code, int) else 2
    if args.command is None:
        parser.print_usage(sys.stderr)
        return 2
    if args.command == "run":
        return _run(args, paths)
    if args.command == "stop":
        return _stop(args)
    if args.command in {"ask", "notify"}:
        return _hidden(args.command)
    if args.command == "watch-events":
        return _watch_events()
    if args.command == "schedules":
        return schedules.run(args)
    return _list(args)
