"""Reconcile owned systemd units with workflow files (004 research S12)."""

from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from bazzite_scheduler.engine.checks import IssueCode
from bazzite_scheduler.engine.model import Reason, Trust, Workflow, WorkflowType
from bazzite_scheduler.host.bridge import HostError
from bazzite_scheduler.storage.active import active_run
from bazzite_scheduler.storage.event_state import EventStateStore
from bazzite_scheduler.storage.folder_state import FolderStateStore
from bazzite_scheduler.storage.owned_files import WATCHER_UNIT
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.schedule_state import ScheduleStateStore
from bazzite_scheduler.storage.unit_files import UnitFileStore
from bazzite_scheduler.storage.workflows import (
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.triggers import SyncProblem, SyncReport, probes, systemd, units
from bazzite_scheduler.triggers.event_model import check as check_event
from bazzite_scheduler.triggers.event_model import watchable_workflows
from bazzite_scheduler.triggers.folder import folder_issues, is_available, stored_folder
from bazzite_scheduler.triggers.schedule import (
    Schedule,
    ScheduleKind,
    calendar_expression,
    stored_schedule,
)


class ScheduleState(StrEnum):
    NEEDS_REVIEW = "needs_review"
    NEEDS_FOLDER = "needs_folder"
    NOT_AVAILABLE = "not_available"
    NEEDS_REPAIR = "needs_repair"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"
    ACTIVE = "active"
    WATCHING = "watching"
    CANNOT_WORK = "cannot_work"


@dataclass(frozen=True)
class WorkflowStatus:
    workflow_id: str
    state: ScheduleState
    next: datetime | None
    last_trigger: datetime | None
    problems: tuple[str, ...]
    reason: str | None = None
    cooldown_hits: int | None = None
    watcher: WatcherStatus | None = None


@dataclass(frozen=True)
class WatcherStatus:
    active: bool
    restarts: int
    started: datetime | None


@dataclass(frozen=True)
class StatusReport:
    workflows: list[WorkflowStatus]
    orphans: list[str]
    watcher: WatcherStatus | None = None


@dataclass(frozen=True)
class UnitChange:
    workflow_id: str
    unit: str
    action: str


@dataclass(frozen=True)
class ScheduleSyncReport(SyncReport):
    unit_changes: tuple[UnitChange, ...] = ()


def _id(unit: str) -> str:
    return unit.removeprefix("bazzite-scheduler-").split(".", 1)[0]


def _starts_now(unit: str) -> bool:
    return unit == WATCHER_UNIT or unit.endswith((".timer", ".path"))


def _schedule(workflow: Workflow | None) -> Schedule | None:
    if workflow is None or workflow.type != WorkflowType.SCHEDULED:
        return None
    try:
        return stored_schedule(workflow)
    except ValueError:
        return None


def _desired(
    workflow: Workflow, schedule: Schedule, *, installed: dict[str, str] | None = None
) -> dict[str, str]:
    expression = calendar_expression(schedule)
    if schedule.kind == ScheduleKind.ADVANCED and expression is not None:
        if installed is None:
            result = systemd.analyze_calendar(expression, 1)
            if not result.valid or result.normalized is None:
                raise ValueError(result.reason or "This expression is not valid.")
            expression = result.normalized
        else:
            # Status batches systemd reads. Reuse the normalized expression when the source matches.
            timer = units.unit_names(workflow.id, schedule.kind)[-1]
            text = installed.get(timer, "")
            lines = text.splitlines()
            if f"# Calendar expression: {expression}" in lines:
                prefix = "# Normalized calendar: "
                expression = next(
                    (
                        line.removeprefix(prefix)
                        for line in lines
                        if line.startswith(prefix)
                    ),
                    expression,
                )
    return units.render(workflow, expression)


def _snapshot(
    files: UnitFileStore, only: str | None = None
) -> tuple[dict[str, str], set[str], tuple[Path, ...]]:
    installed: dict[str, str] = {}
    unowned: set[str] = set()
    for name in files.list_candidates():
        if name != WATCHER_UNIT and only is not None and _id(name) != only:
            continue
        try:
            text = files.read(name)
        except PermissionError:
            unowned.add(name)
        else:
            if text is not None:
                installed[name] = text
    links = tuple(
        link
        for link in files.list_links()
        if link.name == WATCHER_UNIT or only is None or _id(link.name) == only
    )
    return installed, unowned, links


def _report(
    changes: list[UnitChange], problems: list[SyncProblem]
) -> ScheduleSyncReport:
    return ScheduleSyncReport(
        changes=tuple(
            f"{change.action.capitalize()} {change.unit}." for change in changes
        ),
        problems=tuple(problems),
        unit_changes=tuple(changes),
    )


def _sync_folder_path(
    workflow: Workflow,
    name: str,
    state: FolderStateStore,
    *,
    enabled: bool,
    previous: str | None,
    desired: str,
    active_state: str | None,
) -> tuple[str, ...]:
    settings = stored_folder(workflow)
    saved = state.load(workflow.id)
    if (workflow.trigger.enabled and (not enabled or saved is None)) or (
        saved is not None
        and (saved.folder, saved.include_hidden)
        != (settings.path, settings.include_hidden)
    ):
        state.reset(workflow)
    if not workflow.trigger.enabled:
        if enabled:
            systemd.disable(name, now=True)
            return ("disabled",)
        return ()
    if active_state == "failed":
        systemd.reset_failed(list(units.folder_unit_names(workflow.id)))
    if not enabled or active_state not in {None, "active", "activating"}:
        systemd.enable(name, now=True)
        return ("enabled",)
    if previous is not None and _path_setting(previous) != _path_setting(desired):
        systemd.try_restart(name)
        return ("restarted",)
    return ()


def _path_setting(text: str) -> str | None:
    return next(
        (line for line in text.splitlines() if line.startswith("PathChanged=")), None
    )


def sync(workflows: Sequence[Workflow], only: str | None = None) -> ScheduleSyncReport:
    """Apply one batch, leaving conflicting files alone and preserving paused units."""
    files = UnitFileStore()
    state = ScheduleStateStore()
    folder_state = FolderStateStore()
    changes: list[UnitChange] = []
    problems: list[SyncProblem] = []
    try:
        installed, unowned, links = _snapshot(files, only)
    except OSError as error:
        return _report(changes, [SyncProblem(only, "Unit folder", str(error))])

    scheduled = {
        w.id: w
        for w in workflows
        if w.type == WorkflowType.SCHEDULED and (only is None or w.id == only)
    }
    folders = {
        w.id: w
        for w in workflows
        if w.type is WorkflowType.FOLDER_ACTION and (only is None or w.id == only)
    }
    ids = (
        set(scheduled)
        | folders.keys()
        | {_id(name) for name in set(installed) | unowned if name != WATCHER_UNIT}
    )
    ids.update(_id(link.name) for link in links if link.name != WATCHER_UNIT)
    if only is not None:
        ids.add(only)

    blocked = {_id(name) for name in unowned}
    problems.extend(
        SyncProblem(
            None if name == WATCHER_UNIT else _id(name),
            name,
            "This file was not created by Bazzite Scheduler.",
        )
        for name in sorted(unowned)
    )
    desired: dict[str, str] = {}
    switches: dict[str, bool] = {}
    repeating: set[str] = set()
    installed_ids = {_id(name) for name in installed}
    for workflow_id, workflow in scheduled.items():
        schedule = _schedule(workflow)
        if (
            workflow_id in blocked
            or workflow.trust != Trust.TRUSTED
            or schedule is None
        ):
            continue
        # Remove All and imported paused workflows have no installed files to retain.
        if not workflow.trigger.enabled and workflow_id not in installed_ids:
            continue
        try:
            desired.update(_desired(workflow, schedule))
        except (HostError, ValueError) as error:
            blocked.add(workflow_id)
            problems.append(SyncProblem(workflow_id, "Schedule", str(error)))
            continue
        activator = units.unit_names(workflow_id, schedule.kind)[-1]
        for unit in units.unit_names(workflow_id, schedule.kind)[:-1]:
            switches[unit] = False
        switches[activator] = bool(workflow.trigger.enabled)
        if schedule.kind not in {
            ScheduleKind.ONCE,
            ScheduleKind.AFTER_BOOT,
            ScheduleKind.AT_LOGIN,
        }:
            repeating.add(activator)

    folder_paths: dict[str, Workflow] = {}
    now = datetime.now(UTC)
    for workflow_id, workflow in folders.items():
        if workflow_id in blocked or workflow.trust is not Trust.TRUSTED:
            continue
        if not workflow.trigger.enabled and workflow_id not in installed_ids:
            continue
        if folder_issues(workflow, now):
            continue
        try:
            desired.update(units.render(workflow, None))
        except ValueError as error:
            blocked.add(workflow_id)
            problems.append(SyncProblem(workflow_id, "Folder", str(error)))
            continue
        service, path = units.folder_unit_names(workflow_id)
        folder_paths[path] = workflow
        switches[path] = switches[service] = bool(workflow.trigger.enabled)
        repeating.add(path)

    if WATCHER_UNIT not in unowned and watchable_workflows(workflows):
        desired[WATCHER_UNIT] = units.render_watcher()
        switches[WATCHER_UNIT] = True
        repeating.add(WATCHER_UNIT)

    old = {name: text for name, text in installed.items() if _id(name) not in blocked}
    observed_names = sorted(old.keys() | desired.keys())
    try:
        observed = systemd.is_enabled(observed_names) if observed_names else {}
        wanted_active = [
            name
            for name, on in switches.items()
            if on
            and name in repeating
            and name in old
            and observed.get(name) in {"enabled", "enabled-runtime"}
        ]
        shown = systemd.show(wanted_active) if wanted_active else {}
    except HostError as error:
        return _report(changes, [*problems, SyncProblem(only, "systemd", str(error))])

    removed = sorted(
        old.keys() - desired.keys(), key=lambda name: (not _starts_now(name), name)
    )
    for name in removed:
        workflow_id = _id(name)
        if workflow_id in blocked:
            continue
        try:
            if name == WATCHER_UNIT or observed.get(name) in {
                "enabled",
                "enabled-runtime",
            }:
                systemd.disable(name, now=_starts_now(name))
                changes.append(UnitChange(workflow_id, name, "disabled"))
            if files.delete(name):
                changes.append(UnitChange(workflow_id, name, "removed"))
        except (HostError, OSError) as error:
            blocked.add(workflow_id)
            problems.append(SyncProblem(workflow_id, name, str(error)))

    for link in links:
        workflow_id = _id(link.name)
        if workflow_id in blocked or link.name in desired:
            continue
        try:
            if files.delete_link(link):
                changes.append(UnitChange(workflow_id, link.name, "removed"))
        except OSError as error:
            blocked.add(workflow_id)
            problems.append(SyncProblem(workflow_id, link.name, str(error)))

    for name, text in desired.items():
        workflow_id = _id(name)
        if workflow_id in blocked or old.get(name) == text:
            continue
        try:
            files.write(name, text)
            changes.append(UnitChange(workflow_id, name, "written"))
        except OSError as error:
            blocked.add(workflow_id)
            problems.append(SyncProblem(workflow_id, name, str(error)))

    if any(change.action in {"written", "removed"} for change in changes):
        try:
            systemd.daemon_reload()
        except HostError as error:
            return _report(
                changes, [*problems, SyncProblem(only, "systemd", str(error))]
            )
        if removed:
            systemd.reset_failed([name for name in removed if _id(name) not in blocked])

    for name, on in switches.items():
        workflow_id = _id(name)
        if workflow_id in blocked:
            continue
        enabled = observed.get(name) in {"enabled", "enabled-runtime"}
        previous = old.get(name)
        timing_changed = previous is not None and _timer_settings(
            previous
        ) != _timer_settings(desired[name])
        needs_start = name in shown and shown[name].get("ActiveState") not in {
            "active",
            "activating",
        }
        try:
            if name == WATCHER_UNIT:
                if not enabled or previous is None or needs_start:
                    systemd.enable(name, now=True)
                    changes.append(UnitChange(workflow_id, name, "enabled"))
                elif previous != desired[name]:
                    systemd.try_restart(name)
                    changes.append(UnitChange(workflow_id, name, "restarted"))
                continue
            if name in folder_paths:
                actions = _sync_folder_path(
                    folder_paths[name],
                    name,
                    folder_state,
                    enabled=enabled,
                    previous=previous,
                    desired=desired[name],
                    active_state=shown.get(name, {}).get("ActiveState"),
                )
                changes.extend(
                    UnitChange(workflow_id, name, action) for action in actions
                )
                continue
            if _starts_now(name) and previous is not None:
                persistent = "Persistent=true" in desired[name].splitlines()
                if persistent and (timing_changed or (on and not enabled)):
                    systemd.reset_timer_state(name)
                    changes.append(UnitChange(workflow_id, name, "reset"))
                elif timing_changed and on and enabled:
                    systemd.stop_timer(name)
                if timing_changed and "\nOnBootSec=" not in desired[name]:
                    state.delete(workflow_id)
            if on and (not enabled or timing_changed or needs_start):
                systemd.enable(name, now=_starts_now(name))
                changes.append(UnitChange(workflow_id, name, "enabled"))
            elif not on and enabled:
                systemd.disable(name, now=_starts_now(name))
                changes.append(UnitChange(workflow_id, name, "disabled"))
        except (HostError, OSError, ValueError) as error:
            if name in folder_paths and not isinstance(error, HostError):
                blocked.add(workflow_id)
            problems.append(SyncProblem(workflow_id, name, str(error)))

    try:
        state_ids = [only] if only is not None else state.list_ids()
    except OSError as error:
        return _report(
            changes, [*problems, SyncProblem(only, "Schedule state", str(error))]
        )
    for workflow_id in (ids | set(state_ids)) - scheduled.keys() - blocked:
        try:
            state.delete(workflow_id)
        except OSError as error:
            problems.append(SyncProblem(workflow_id, "Schedule state", str(error)))
    try:
        folder_ids = {only} if only is not None else folder_state.list_ids()
        for workflow_id in folder_ids - folders.keys() - blocked:
            folder_state.delete(workflow_id)
    except (OSError, ValueError) as error:
        problems.append(SyncProblem(only, "Folder state", str(error)))
    return _report(changes, problems)


def _timer_settings(text: str) -> tuple[str, ...]:
    _, _, settings = text.partition("[Timer]\n")
    return tuple(line for line in settings.splitlines() if not line.startswith("#"))


def status(workflows: Sequence[Workflow]) -> tuple[list[WorkflowStatus], list[str]]:
    report = status_report(workflows)
    return report.workflows, report.orphans


def status_report(workflows: Sequence[Workflow]) -> StatusReport:
    """Read the installed units and manager state in at most three host calls."""
    installed, unowned, links = _snapshot(UnitFileStore())
    relevant = [
        workflow for workflow in workflows if workflow.type == WorkflowType.SCHEDULED
    ]
    folders = [
        workflow
        for workflow in workflows
        if workflow.type is WorkflowType.FOLDER_ACTION
    ]
    ids = {workflow.id for workflow in (*relevant, *folders)}
    orphan_names = set(installed) | unowned | {link.name for link in links}
    wanted: dict[str, tuple[str, ...]] = {}
    schedules: dict[str, Schedule] = {}
    installed_ids = {_id(name) for name in set(installed) | unowned}
    for workflow in relevant:
        schedule = _schedule(workflow)
        if (
            workflow.trust == Trust.TRUSTED
            and schedule is not None
            and (workflow.trigger.enabled or workflow.id in installed_ids)
        ):
            schedules[workflow.id] = schedule
            wanted[workflow.id] = units.unit_names(workflow.id, schedule.kind)
    names = sorted(
        {name for group in wanted.values() for name in group if name in installed}
    )
    event_workflows = [
        workflow for workflow in workflows if workflow.type is WorkflowType.EVENT
    ]
    folder_names = {
        name
        for folder in folders
        for name in units.folder_unit_names(folder.id)
        if name in installed
    }
    manager_names = sorted(set(names) | folder_names)
    if event_workflows and WATCHER_UNIT in installed:
        manager_names.append(WATCHER_UNIT)
    enabled = systemd.is_enabled(manager_names) if manager_names else {}
    timers = systemd.list_timers() if names else {}
    shown = systemd.show(manager_names) if manager_names else {}
    rows: list[WorkflowStatus] = []
    for workflow in relevant:
        workflow_id = workflow.id
        state = ScheduleState.PAUSED
        problems: list[str] = []
        timer = None
        schedule = schedules.get(workflow_id)
        if workflow.trust != Trust.TRUSTED:
            state = ScheduleState.NEEDS_REVIEW
            if workflow_id in installed_ids:
                problems.append("unit_out_of_date")
        elif schedule is not None:
            try:
                expected = _desired(workflow, schedule, installed=installed)
            except ValueError:
                expected = units.render(workflow, calendar_expression(schedule))
                problems.append("unit_out_of_date")
            activator = wanted[workflow_id][-1]
            timer = timers.get(activator)
            on = bool(workflow.trigger.enabled)
            actual = enabled.get(activator) in {"enabled", "enabled-runtime"}
            for name, text in expected.items():
                if name in unowned:
                    problems.append("not_owned")
                elif name not in installed:
                    problems.append(
                        "timer_missing" if _starts_now(name) else "service_missing"
                    )
                elif installed[name] != text:
                    problems.append("unit_out_of_date")
                if name != activator and enabled.get(name) in {
                    "enabled",
                    "enabled-runtime",
                }:
                    problems.append("enabled_mismatch")
            if activator in installed and on != actual:
                problems.append("enabled_mismatch")
            finished = (
                schedule.kind == ScheduleKind.ONCE
                and _once_passed(schedule)
                and (timer is None or timer.next is None)
            )
            if (
                on
                and _starts_now(activator)
                and activator in installed
                and schedule.kind not in {ScheduleKind.ONCE, ScheduleKind.AFTER_BOOT}
                and shown.get(activator, {}).get("ActiveState") != "active"
            ):
                problems.append("timer_not_active")
            if any(
                _id(name) == workflow_id and name not in expected
                for name in orphan_names
            ):
                problems.append("unit_out_of_date")
            if problems:
                state = ScheduleState.NEEDS_REPAIR
            elif active_run(workflow_id):
                state = ScheduleState.RUNNING
            elif on:
                state = ScheduleState.FINISHED if finished else ScheduleState.ACTIVE
        rows.append(
            WorkflowStatus(
                workflow_id,
                state,
                timer.next if timer else None,
                timer.last if timer else None,
                tuple(dict.fromkeys(problems)),
            )
        )
    folder_state = FolderStateStore()
    runs = RunRecordStore()
    for folder in folders:
        state, folder_problems, reason = _folder_status(
            folder, installed, unowned, orphan_names, enabled, shown, folder_state, runs
        )
        rows.append(
            WorkflowStatus(folder.id, state, None, None, folder_problems, reason)
        )
    watcher = None
    if event_workflows:
        watcher = _watcher_status(shown.get(WATCHER_UNIT, {}))
        event_rows, needed = _event_status(
            event_workflows, installed, unowned, enabled, watcher
        )
        rows.extend(event_rows)
        if needed:
            orphan_names.discard(WATCHER_UNIT)
    return StatusReport(
        rows, sorted(name for name in orphan_names if _id(name) not in ids), watcher
    )


def _folder_status(
    workflow: Workflow,
    installed: Mapping[str, str],
    unowned: set[str],
    existing: set[str],
    enabled: Mapping[str, str],
    shown: Mapping[str, Mapping[str, str]],
    state_store: FolderStateStore,
    runs: RunRecordStore,
) -> tuple[ScheduleState, tuple[str, ...], str | None]:
    if workflow.trust is not Trust.TRUSTED:
        return ScheduleState.NEEDS_REVIEW, (), None
    if issues := folder_issues(workflow, datetime.now(UTC)):
        return ScheduleState.NEEDS_FOLDER, (), issues[0].message

    settings = stored_folder(workflow)
    on = bool(workflow.trigger.enabled)
    if not on and not settings.path.is_dir():
        return ScheduleState.NEEDS_FOLDER, (), "Folder not found"

    saved = state_store.load(workflow.id)
    mount = (
        saved.mount_point
        if saved
        and (saved.folder, saved.include_hidden)
        == (settings.path, settings.include_hidden)
        else None
    )
    available = is_available(settings.path, mount)
    service, path = units.folder_unit_names(workflow.id)
    existing_names = {name for name in existing if _id(name) == workflow.id}
    problems: list[str] = []
    if available and (on or existing_names):
        expected = units.render(workflow, None)
        for name in (path, service):
            if name in unowned:
                problems.append("not_owned")
            elif name not in installed:
                problems.append("path_missing" if name == path else "service_missing")
            else:
                if installed[name] != expected[name]:
                    problems.append("unit_out_of_date")
                if on != (enabled.get(name) in {"enabled", "enabled-runtime"}):
                    problems.append("enabled_mismatch")
        if existing_names - expected.keys():
            problems.append("unit_out_of_date")
        if (
            on
            and path in installed
            and shown.get(path, {}).get("ActiveState") not in {"active", "activating"}
        ):
            problems.append("path_not_active")

    if problems:
        return ScheduleState.NEEDS_REPAIR, tuple(dict.fromkeys(problems)), None
    if active_run(workflow.id):
        return ScheduleState.RUNNING, (), None
    if not on:
        latest = runs.latest(workflow.id)
        reason = (
            "it kept triggering itself"
            if latest and latest.reason is Reason.LOOP_GUARD
            else None
        )
        return ScheduleState.PAUSED, (), reason
    if not available:
        return ScheduleState.NOT_AVAILABLE, (), str(settings.path)
    return ScheduleState.WATCHING, (), None


def _watcher_status(properties: dict[str, str]) -> WatcherStatus:
    try:
        restarts = max(0, int(properties.get("NRestarts", "")))
    except ValueError:
        restarts = 0
    timestamp = properties.get("ExecMainStartTimestamp", "")
    started = None
    if timestamp.startswith("@"):
        with suppress(OSError, OverflowError, ValueError):
            started = datetime.fromtimestamp(float(timestamp[1:]), UTC)
    return WatcherStatus(properties.get("ActiveState") == "active", restarts, started)


def _event_status(
    workflows: Sequence[Workflow],
    installed: dict[str, str],
    unowned: set[str],
    enabled: dict[str, str],
    watcher: WatcherStatus,
) -> tuple[list[WorkflowStatus], bool]:
    problems = []
    if WATCHER_UNIT in unowned:
        problems.append("watcher_out_of_date")
    elif WATCHER_UNIT not in installed:
        problems.append("watcher_missing")
    else:
        if installed[WATCHER_UNIT] != units.render_watcher() or enabled.get(
            WATCHER_UNIT
        ) not in {"enabled", "enabled-runtime"}:
            problems.append("watcher_out_of_date")
        if not watcher.active:
            problems.append("watcher_not_active")
    caps = probes.capabilities()
    state_store = EventStateStore()
    cooldown_hits = state_store.read_watcher().cooldown_hits
    rows = []
    needed = False
    for workflow in workflows:
        reason = None
        row_problems: tuple[str, ...] = ()
        issues = check_event(workflow, caps)
        cannot_work = next(
            (issue for issue in issues if issue.code is IssueCode.NO_WORKING_EVENT),
            None,
        )
        is_enabled = bool(workflow.trigger.enabled)
        if workflow.trust is Trust.TRUSTED and is_enabled and not issues:
            needed = True
        if workflow.trust is not Trust.TRUSTED:
            state = ScheduleState.NEEDS_REVIEW
        elif cannot_work is not None:
            state = ScheduleState.CANNOT_WORK
            reason = cannot_work.message
        elif is_enabled and problems:
            state = ScheduleState.NEEDS_REPAIR
            row_problems = tuple(problems)
        elif active_run(workflow.id):
            state = ScheduleState.RUNNING
        elif not is_enabled:
            state = ScheduleState.PAUSED
        else:
            state = ScheduleState.WATCHING
        last_start = state_store.read_run(workflow.id).last_start
        rows.append(
            WorkflowStatus(
                workflow.id,
                state,
                None,
                last_start,
                row_problems,
                reason,
                cooldown_hits.get(workflow.id, 0),
                watcher,
            )
        )
    return rows, needed


def _once_passed(schedule: Schedule) -> bool:
    return (
        schedule.date is not None
        and schedule.time is not None
        and datetime.combine(schedule.date, schedule.time) < datetime.now()
    )


def remove_all(store: WorkflowStore) -> ScheduleSyncReport:
    """Remove owned units and switch off future runs while keeping the workflows."""
    report = sync([])
    problems = list(report.problems)
    for entry in store.list():
        workflow = entry.workflow
        if workflow is None or workflow.type not in {
            WorkflowType.SCHEDULED,
            WorkflowType.FOLDER_ACTION,
            WorkflowType.EVENT,
        }:
            continue
        try:
            store.update_fields(workflow.id, enabled=False)
        except (OSError, WorkflowLoadError, WorkflowNotFound) as error:
            problems.append(SyncProblem(workflow.id, "Workflow", str(error)))
    return ScheduleSyncReport(report.changes, tuple(problems), report.unit_changes)
