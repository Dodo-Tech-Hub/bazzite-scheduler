"""Pure rendering of systemd user units (004 contracts/units.md)."""

import re
import unicodedata

from bazzite_scheduler.engine.model import UUID_PATTERN, Workflow
from bazzite_scheduler.storage.owned_files import (
    WATCHER_MARKER,
    WATCHER_UNIT,
    marker_line,
)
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
ExecStart=/usr/bin/flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler watch-events
Restart=on-failure
RestartSec=5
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


def render(workflow: Workflow, normalized_calendar: str | None) -> dict[str, str]:
    """Render validated schedule fields with the calendar supplied by systemd-analyze."""
    if workflow.trigger.schedule is None:
        raise ValueError("This workflow has no schedule.")
    schedule = parse_schedule(workflow.trigger.schedule)
    names = unit_names(workflow.id, schedule.kind)
    description = "".join(
        char
        for char in workflow.name
        if char != "\\" and unicodedata.category(char) not in {"Cc", "Zl", "Zp"}
    ).replace("%", "%%")
    header = (
        f"{marker_line(workflow.id)}\n"
        f"[Unit]\nDescription=Bazzite Scheduler: {description}\n\n"
    )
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
