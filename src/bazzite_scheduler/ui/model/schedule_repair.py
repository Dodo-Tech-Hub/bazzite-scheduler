"""Presentation of schedule repair outcomes and systemd diagnostics (004 FR-031, FR-038)."""

from collections.abc import Mapping, Sequence

from bazzite_scheduler.engine.model import Trust
from bazzite_scheduler.triggers.unit_sync import WorkflowStatus


def needs_schedule_repair(
    rows: Sequence[WorkflowStatus], orphans: Sequence[str]
) -> bool:
    return bool(orphans) or any(row.problems for row in rows)


def repair_result_text(changed: bool, needs_repair: bool) -> str:
    if needs_repair:
        return "Some schedules still need repair."
    return "Schedules repaired." if changed else "Schedules are in order."


def diagnostics_text(
    units: Sequence[str],
    trust: Trust,
    status: WorkflowStatus | None,
    states: Mapping[str, Mapping[str, str]] | None = None,
    *,
    error: str | None = None,
) -> str:
    lines = [f"Unit: {unit}" for unit in units]
    if trust is not Trust.TRUSTED:
        lines.append("Off until reviewed")
    if status is not None:
        if "not_owned" in status.problems:
            lines.append("A unit file was not created by Bazzite Scheduler.")
        for label, value in (
            ("Next trigger", status.next),
            ("Last trigger", status.last_trigger),
        ):
            if value is not None:
                lines.append(
                    f"{label}: {value.astimezone().isoformat(timespec='seconds')}"
                )
    if states:
        for unit in units:
            state = states.get(unit, {}).get("ActiveState")
            if state:
                lines.append(f"{unit}: {state}")
    if error:
        lines.append(error)
    return "\n".join(lines)


def event_diagnostics_text(status: WorkflowStatus | None) -> str:
    if status is None:
        return "No watcher diagnostics yet."
    lines = []
    if (watcher := status.watcher) is not None:
        lines.append(f"Managed by systemd · Restarts: {watcher.restarts}")
        label = "Last restart" if watcher.restarts else "Last start"
        started = (
            watcher.started.astimezone().isoformat(sep=" ", timespec="seconds")
            if watcher.started is not None
            else "Unavailable"
        )
        lines.append(f"{label}: {started}")
    if status.cooldown_hits is not None:
        lines.append(f"Skipped by cooldown: {status.cooldown_hits}")
    lines.extend(status.problems)
    if status.reason:
        lines.append(status.reason)
    return "\n".join(lines) or "No watcher diagnostics yet."
