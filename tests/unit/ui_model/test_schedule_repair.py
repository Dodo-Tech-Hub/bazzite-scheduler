import pytest

from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus
from bazzite_scheduler.ui.model.schedule_repair import (
    needs_schedule_repair,
    repair_result_text,
)


def test_banner_uses_unresolved_problems_and_orphans() -> None:
    active = WorkflowStatus("id", ScheduleState.ACTIVE, None, None, ())
    broken = WorkflowStatus(
        "id", ScheduleState.NEEDS_REPAIR, None, None, ("timer_missing",)
    )
    assert not needs_schedule_repair([active], [])
    assert needs_schedule_repair([broken], [])
    assert needs_schedule_repair([], ["orphan.timer"])


@pytest.mark.parametrize(
    ("changed", "needs_repair", "message"),
    [
        (True, False, "Schedules repaired."),
        (False, False, "Schedules are in order."),
        (True, True, "Some schedules still need repair."),
    ],
)
def test_repair_result_text(changed: bool, needs_repair: bool, message: str) -> None:
    assert repair_result_text(changed, needs_repair) == message
