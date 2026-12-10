"""Schedule.if_running and RunRecordReasons (004 data model and research S10)."""

from datetime import UTC, datetime, timedelta

import pytest

from bazzite_scheduler.engine.hooks import RUN, WAIT_AND_RUN, Skip
from bazzite_scheduler.engine.model import ItemList, TriggerSettings, WorkflowType
from bazzite_scheduler.storage.schedule_state import ScheduleState, ScheduleStateStore
from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.triggers.schedule_run import ScheduleRunHooks
from tests.unit.builders import make_workflow

END = datetime(2026, 12, 10, 12, 2, 30, tzinfo=UTC)


@pytest.mark.parametrize(("mode", "catch_up"), [("skip", True), ("queue", False)])
def test_overlap_is_decided_once_and_the_regular_tick_can_run(
    monkeypatch: pytest.MonkeyPatch, mode: str, catch_up: bool
) -> None:
    def next_minute(
        expression: str, iterations: int, base: datetime | None = None
    ) -> systemd.CalendarResult:
        assert base is not None
        elapse = base.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return systemd.CalendarResult(True, None, expression, (elapse,))

    monkeypatch.setattr(systemd, "analyze_calendar", next_minute)
    workflow = make_workflow(
        type=WorkflowType.SCHEDULED,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            schedule={
                "kind": "every_minutes",
                "interval": 1,
                "catch_up": catch_up,
                "random_delay_minutes": 0,
                "if_running": mode,
            },
        ),
    )
    state = ScheduleStateStore()
    state.write(workflow.id, ScheduleState(END - timedelta(seconds=150), END))
    items = ItemList.empty()
    resumed = END + timedelta(seconds=1)
    first = ScheduleRunHooks().before_start(workflow, items, resumed)

    if mode == "skip":
        assert isinstance(first, Skip)
        assert first.reason == "already_running"
        assert state.read(workflow.id) == ScheduleState()
        expected = RUN
    else:
        assert first is WAIT_AND_RUN
        assert state.read(workflow.id) == ScheduleState(last_start=resumed)
        expected = WAIT_AND_RUN

    assert (
        ScheduleRunHooks().before_start(workflow, items, END + timedelta(seconds=30))
        is expected
    )
