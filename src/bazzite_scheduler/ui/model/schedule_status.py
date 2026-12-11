"""Schedule status text for the editor and workflow list (004 FR-024, FR-025)."""

from datetime import datetime

from bazzite_scheduler.engine.model import RunRecord, Trust, Workflow, WorkflowType
from bazzite_scheduler.triggers.schedule import ScheduleKind
from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus
from bazzite_scheduler.ui.model.run_history import run_result_label
from bazzite_scheduler.ui.model.schedule_form import format_run_time, locale_clock_24h


def schedule_state_label(state: ScheduleState) -> str:
    return state.value.replace("_", " ").capitalize()


def schedule_status_text(
    workflow: Workflow,
    status: WorkflowStatus | None,
    latest: RunRecord | None = None,
    *,
    now: datetime | None = None,
    clock_24h: bool | None = None,
) -> str:
    """Format a supplied manager snapshot without querying systemd."""
    current = now if now is not None else datetime.now().astimezone()
    use_24h = locale_clock_24h() if clock_24h is None else clock_24h

    def display_time(moment: datetime) -> str:
        if now is not None:
            return format_run_time(moment, current, use_24h)
        local = moment.astimezone()
        # Keep today's local date while using the offset at the occurrence.
        return format_run_time(local, current.replace(tzinfo=local.tzinfo), use_24h)

    if status is not None:
        state = status.state
    elif workflow.trust is Trust.UNTRUSTED:
        state = ScheduleState.NEEDS_REVIEW
    elif not workflow.trigger.enabled:
        state = ScheduleState.PAUSED
    else:
        state = (
            ScheduleState.WATCHING
            if workflow.type is WorkflowType.EVENT
            else ScheduleState.ACTIVE
        )
    text = schedule_state_label(state)
    if status is not None and status.reason:
        text += f": {status.reason}"
    if state is ScheduleState.ACTIVE:
        kind = (workflow.trigger.schedule or {}).get("kind")
        if status is not None and status.next is not None:
            text = f"Next run: {display_time(status.next)}"
        elif kind == ScheduleKind.AT_LOGIN:
            text = "At next login"
        elif kind == ScheduleKind.AFTER_BOOT:
            text = "After the next start"
    if latest is not None and latest.result is not None:
        text += (
            f"\nLast run: {display_time(latest.started)} · {run_result_label(latest)}"
        )
    return text
