from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from bazzite_scheduler.engine.model import (
    Reason,
    RunResult,
    Trigger,
    TriggerSettings,
    Trust,
    WorkflowType,
)
from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus
from bazzite_scheduler.ui.model.schedule_status import schedule_status_text
from tests.unit.builders import make_record, make_workflow

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


def test_active_schedule_uses_manager_time_and_latest_record() -> None:
    workflow = make_workflow(
        type=WorkflowType.SCHEDULED, trigger=TriggerSettings(enabled=True)
    )
    next_run = datetime(2026, 12, 5, 8, tzinfo=UTC)
    last_run = datetime(2026, 12, 4, 8, tzinfo=UTC)
    status = WorkflowStatus(workflow.id, ScheduleState.ACTIVE, next_run, None, ())
    latest = make_record(
        workflow.id,
        started=last_run,
        ended=last_run,
        trigger=Trigger.SCHEDULE,
        result=RunResult.SKIPPED,
        reason=Reason.ALREADY_RUNNING,
    )
    assert schedule_status_text(workflow, status, latest, now=NOW, clock_24h=True) == (
        "Next run: tomorrow at 08:00\nLast run: today at 08:00 · Skipped: Already running"
    )


@pytest.mark.parametrize(
    ("state", "text"),
    [
        (ScheduleState.FINISHED, "Finished"),
        (ScheduleState.PAUSED, "Paused"),
        (ScheduleState.NEEDS_REVIEW, "Needs review"),
        (ScheduleState.NEEDS_REPAIR, "Needs repair"),
        (ScheduleState.RUNNING, "Running"),
    ],
)
def test_status_hides_next_time_when_inactive(state: ScheduleState, text: str) -> None:
    workflow = make_workflow(type=WorkflowType.SCHEDULED)
    status = WorkflowStatus(workflow.id, state, NOW, None, ())
    assert schedule_status_text(workflow, status, now=NOW, clock_24h=True) == text


def test_status_fallback_respects_trust_and_switch() -> None:
    paused = make_workflow(type=WorkflowType.SCHEDULED)
    untrusted = make_workflow(type=WorkflowType.SCHEDULED, trust=Trust.UNTRUSTED)
    assert schedule_status_text(paused, None) == "Paused"
    assert schedule_status_text(untrusted, None) == "Needs review"


def test_next_time_uses_offset_at_occurrence() -> None:
    workflow = make_workflow(type=WorkflowType.SCHEDULED)
    zone = ZoneInfo("Europe/Berlin")
    now = datetime(2027, 3, 27, 12, tzinfo=zone)
    status = WorkflowStatus(
        workflow.id,
        ScheduleState.ACTIVE,
        datetime(2027, 3, 28, 6, tzinfo=UTC),
        None,
        (),
    )
    assert schedule_status_text(workflow, status, now=now, clock_24h=False) == (
        "Next run: tomorrow at 8:00 AM"
    )
