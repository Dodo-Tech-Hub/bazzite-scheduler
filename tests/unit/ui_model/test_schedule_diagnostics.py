from datetime import UTC, datetime

from bazzite_scheduler.engine.model import Trust
from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus
from bazzite_scheduler.ui.model.schedule_repair import diagnostics_text

ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
SERVICE = f"bazzite-scheduler-{ID}.service"
TIMER = f"bazzite-scheduler-{ID}.timer"


def test_copy_diagnostics_lists_exact_units_manager_times_and_states() -> None:
    next_run = datetime(2026, 12, 5, 8, tzinfo=UTC)
    previous_run = datetime(2026, 12, 4, 8, tzinfo=UTC)
    status = WorkflowStatus(
        ID, ScheduleState.NEEDS_REPAIR, next_run, previous_run, ("not_owned",)
    )
    text = diagnostics_text(
        (SERVICE, TIMER),
        Trust.TRUSTED,
        status,
        {TIMER: {"ActiveState": "active"}, SERVICE: {"ActiveState": "inactive"}},
    )
    assert text.splitlines() == [
        f"Unit: {SERVICE}",
        f"Unit: {TIMER}",
        "A unit file was not created by Bazzite Scheduler.",
        f"Next trigger: {next_run.astimezone().isoformat(timespec='seconds')}",
        f"Last trigger: {previous_run.astimezone().isoformat(timespec='seconds')}",
        f"{SERVICE}: inactive",
        f"{TIMER}: active",
    ]


def test_diagnostics_show_review_and_host_error_even_without_timing() -> None:
    assert diagnostics_text(
        (SERVICE,), Trust.UNTRUSTED, None, error="Host unavailable"
    ) == (f"Unit: {SERVICE}\nOff until reviewed\nHost unavailable")
