"""Pure rendering of systemd user units (004 contracts/units.md)."""

import re
import unicodedata
from collections.abc import Callable

from bazzite_scheduler.engine.model import UUID_PATTERN, Workflow, WorkflowType
from bazzite_scheduler.storage.owned_files import (
    WATCHER_MARKER,
    WATCHER_UNIT,
    marker_line,
)
from bazzite_scheduler.triggers.folder import check_folder
from bazzite_scheduler.triggers.schedule import (
    ScheduleKind,
    calendar_expression,
    parse_schedule,
)

_PREFIX = "bazzite-scheduler-"
_UNIT_SUFFIXES = {".service", ".timer", ".path"}
_CALENDAR = re.compile(r"[A-Za-z0-9 ,.:*/~+_-]{1,200}")


def is_owned_name(name: str) -> bool:
    """Check the reserved name shape. File ownership also needs a marker."""
    if name == WATCHER_UNIT:
        return True
    stem, dot, suffix = name.rpartition(".")
    return (
        dot + suffix in _UNIT_SUFFIXES
        and stem.startswith(_PREFIX)
        and UUID_PATTERN.fullmatch(stem.removeprefix(_PREFIX)) is not None
    )


def render_watcher() -> str:
    return f"""{WATCHER_MARKER}
[Unit]
Description=Bazzite Scheduler: event watcher
DefaultDependencies=no
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=exec
ExecStart=/usr/bin/flatpak run --die-with-parent --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler watch-events
Restart=on-failure
RestartSec=4
TimeoutStopSec=10

[Install]
WantedBy=graphical-session.target
"""


def unit_names(workflow_id: str, kind: ScheduleKind) -> tuple[str, ...]:
    if not UUID_PATTERN.fullmatch(workflow_id):
        raise ValueError("Invalid workflow ID.")
    service = f"{_PREFIX}{workflow_id}.service"
    if kind == ScheduleKind.AT_LOGIN:
        return (service,)
    return (service, f"{_PREFIX}{workflow_id}.timer")


def folder_unit_names(workflow_id: str) -> tuple[str, str]:
    (service,) = unit_names(workflow_id, ScheduleKind.AT_LOGIN)
    return service, f"{_PREFIX}{workflow_id}.path"


def _unit_header(workflow: Workflow) -> str:
    if not UUID_PATTERN.fullmatch(workflow.id):
        raise ValueError("Invalid workflow ID.")
    description = "".join(
        char
        for char in workflow.name
        if char != "\\" and unicodedata.category(char) not in {"Cc", "Zl", "Zp"}
    ).replace("%", "%%")
    return (
        f"{marker_line(workflow.id)}\n"
        f"[Unit]\nDescription=Bazzite Scheduler: {description}\n\n"
    )


def render_path_unit(workflow: Workflow) -> str:
    folder = workflow.trigger.folder
    if folder is None or not isinstance(path := folder.get("path"), str):
        raise ValueError("Choose a folder.")
    if problem := check_folder(path):
        raise ValueError(problem)
    escaped = path.replace("%", "%%")
    return (
        _unit_header(workflow)
        + f"[Path]\nPathChanged={escaped}\n\n[Install]\nWantedBy=paths.target\n"
    )


def render_folder_service(workflow: Workflow) -> str:
    return (
        _unit_header(workflow).rstrip("\n")
        + "\nStartLimitIntervalSec=60\nStartLimitBurst=30\n\n"
        "[Service]\nType=exec\n"
        "ExecStart=/usr/bin/flatpak run --command=bazzite-scheduler "
        f'io.github.dodotechhub.bazzitescheduler run {workflow.id} --trigger "Folder change"\n'
        "TimeoutStopSec=30\n\n[Install]\nWantedBy=default.target\n"
    )


def _render_folder(workflow: Workflow, _calendar: str | None) -> dict[str, str]:
    service, path = folder_unit_names(workflow.id)
    return {service: render_folder_service(workflow), path: render_path_unit(workflow)}


def _render_schedule(
    workflow: Workflow, normalized_calendar: str | None
) -> dict[str, str]:
    """Render validated schedule fields with the calendar supplied by systemd-analyze."""
    if workflow.trigger.schedule is None:
        raise ValueError("This workflow has no schedule.")
    schedule = parse_schedule(workflow.trigger.schedule)
    names = unit_names(workflow.id, schedule.kind)
    header = _unit_header(workflow)
    service = (
        header + "[Service]\nType=exec\n"
        "ExecStart=/usr/bin/flatpak run --command=bazzite-scheduler "
        f"io.github.dodotechhub.bazzitescheduler run {workflow.id} --trigger Schedule\n"
        "TimeoutStopSec=30\n"
    )
    if schedule.kind == ScheduleKind.AT_LOGIN:
        return {names[0]: service + "\n[Install]\nWantedBy=default.target\n"}

    # 004 data-model Schedule.delay_minutes, Schedule.catch_up and Schedule.random_delay_minutes.
    timer = header + "[Timer]\n"
    if schedule.kind == ScheduleKind.AFTER_BOOT:
        delay = schedule.delay_minutes
        if delay is None or not 0 <= delay <= 60:
            raise ValueError("Pick a delay from 0 to 60 minutes.")
        boot_delay = f"{delay}min" if delay else "1s"
        timer += f"OnBootSec={boot_delay}\nAccuracySec=1s\n"
    else:
        if not _CALENDAR.fullmatch(normalized_calendar or ""):
            raise ValueError("This normalized calendar expression is not valid.")
        if schedule.kind == ScheduleKind.ADVANCED:
            timer += f"# Calendar expression: {calendar_expression(schedule)}\n"
            timer += f"# Normalized calendar: {normalized_calendar}\n"
        persistent = "true" if schedule.catch_up else "false"
        timer += f"OnCalendar={normalized_calendar}\nAccuracySec=1s\nPersistent={persistent}\n"
    if schedule.random_delay_minutes:
        timer += f"RandomizedDelaySec={schedule.random_delay_minutes}min\n"
    timer += "\n[Install]\nWantedBy=timers.target\n"
    return {names[0]: service, names[1]: timer}


_RENDERERS: dict[WorkflowType, Callable[[Workflow, str | None], dict[str, str]]] = {
    WorkflowType.FOLDER_ACTION: _render_folder,
}


def render(workflow: Workflow, normalized_calendar: str | None) -> dict[str, str]:
    """Render the user units for a folder or scheduled workflow."""
    return _RENDERERS.get(workflow.type, _render_schedule)(
        workflow, normalized_calendar
    )
