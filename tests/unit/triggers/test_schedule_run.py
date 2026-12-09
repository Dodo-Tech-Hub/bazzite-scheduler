"""Run hooks for a schedule according to 004 research S7, S10 and S15."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from bazzite_scheduler.engine.hooks import RUN, WAIT_AND_RUN, Quiet, Skip
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import ItemList, RunResult, Workflow, WorkflowType
from bazzite_scheduler.storage.schedule_state import ScheduleState, ScheduleStateStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import schedule_run, systemd
from bazzite_scheduler.triggers.schedule_run import ScheduleRunHooks
from tests.unit.builders import make_record

NOW = datetime(2026, 12, 10, 12, 2, 30, tzinfo=UTC)
ITEMS = ItemList.empty()


@pytest.fixture
def daily() -> Workflow:
    return WorkflowStore().load_path(
        Path("tests/fixtures/workflows/v1/scheduled_daily.json")
    )


def change(workflow: Workflow, **schedule: object) -> Workflow:
    return replace(
        workflow,
        trigger=replace(
            workflow.trigger, schedule={**(workflow.trigger.schedule or {}), **schedule}
        ),
    )


def test_paused_or_manual_schedule_ends_quietly(daily: Workflow) -> None:
    hooks = ScheduleRunHooks()
    paused = replace(daily, trigger=replace(daily.trigger, enabled=False))
    manual = replace(daily, type=WorkflowType.MANUAL)
    for workflow in (paused, manual):
        decision = hooks.before_start(workflow, ITEMS, NOW)
        assert isinstance(decision, Quiet)
        assert "has no active schedule" in decision.message


def test_run_records_start_and_end(daily: Workflow) -> None:
    hooks = ScheduleRunHooks()
    assert hooks.before_start(daily, ITEMS, NOW) is RUN
    state = ScheduleStateStore()
    assert state.read(daily.id) == ScheduleState(last_start=NOW)
    end = NOW + timedelta(seconds=1)
    record = make_record(daily.id, started=NOW, ended=end, result=RunResult.SUCCEEDED)
    assert hooks.after_run(daily, RunOutcome(record, ITEMS, 0)) is False
    assert state.read(daily.id) == ScheduleState(last_start=NOW, last_end=end)


def test_after_boot_runs_only_once_for_each_boot(
    daily: Workflow, monkeypatch: pytest.MonkeyPatch
) -> None:
    boot = change(daily, kind="after_boot", delay_minutes=5)
    schedule = dict(boot.trigger.schedule or {})
    del schedule["time"]
    boot = replace(boot, trigger=replace(boot.trigger, schedule=schedule))
    monkeypatch.setattr(schedule_run, "current_boot_id", lambda: "first")
    assert ScheduleRunHooks().before_start(boot, ITEMS, NOW) is RUN
    decision = ScheduleRunHooks().before_start(boot, ITEMS, NOW)
    assert isinstance(decision, Quiet)
    assert "already ran" in decision.message
    monkeypatch.setattr(schedule_run, "current_boot_id", lambda: "second")
    assert ScheduleRunHooks().before_start(boot, ITEMS, NOW) is RUN
    assert ScheduleStateStore().read(daily.id).boot_id == "second"


def test_catch_up_off_after_missed_run(
    daily: Workflow, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[datetime | None] = []

    def future(
        expression: str, iterations: int, base: datetime | None = None
    ) -> systemd.CalendarResult:
        calls.append(base)
        return systemd.CalendarResult(
            True, None, expression, (NOW + timedelta(hours=12),)
        )

    monkeypatch.setattr(systemd, "analyze_calendar", future)
    workflow = change(daily, catch_up=False, random_delay_minutes=5)
    decision = ScheduleRunHooks().before_start(workflow, ITEMS, NOW)
    assert isinstance(decision, Quiet)
    assert "missed its time" in decision.message
    assert calls == [NOW - timedelta(minutes=7)]


@pytest.mark.parametrize("mode", ["skip", "queue"])
def test_minute_overlap_is_consumed_before_the_next_normal_tick(
    daily: Workflow, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    def next_minute(
        expression: str, iterations: int, base: datetime | None = None
    ) -> systemd.CalendarResult:
        assert base is not None
        return systemd.CalendarResult(
            True,
            None,
            expression,
            (base.replace(second=0, microsecond=0) + timedelta(minutes=1),),
        )

    monkeypatch.setattr(systemd, "analyze_calendar", next_minute)
    interval = change(daily, kind="every_minutes", interval=1, if_running=mode)
    schedule = dict(interval.trigger.schedule or {})
    del schedule["time"]
    interval = replace(interval, trigger=replace(interval.trigger, schedule=schedule))
    state = ScheduleStateStore()
    state.write(
        interval.id,
        ScheduleState(last_start=NOW - timedelta(seconds=150), last_end=NOW),
    )
    decision = ScheduleRunHooks().before_start(
        interval, ITEMS, NOW + timedelta(seconds=1)
    )
    if mode == "skip":
        assert isinstance(decision, Skip)
        assert decision.reason == "already_running"
    else:
        assert decision is WAIT_AND_RUN
    assert ScheduleRunHooks().before_start(
        interval, ITEMS, NOW + timedelta(seconds=30)
    ) in {RUN, WAIT_AND_RUN}
