"""Exercise the normal CLI entry point with stored Scheduled workflows."""

from datetime import UTC, datetime, timedelta

import pytest

from bazzite_scheduler.cli import main as cli
from bazzite_scheduler.engine import launch
from bazzite_scheduler.engine.model import Reason, RunRecord, RunResult, Trust, Workflow
from bazzite_scheduler.storage.schedule_state import ScheduleState, ScheduleStateStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import systemd
from tests.integration.support import install_fixture, run_cli


def test_paused_schedule_exits_quietly_without_a_record() -> None:
    workflow_id = install_fixture("scheduled_daily.json")
    store = WorkflowStore()
    store.update_fields(workflow_id, enabled=False)
    result = run_cli("run", workflow_id, "--trigger", "Schedule")
    assert result.returncode == 0
    assert "has no active schedule" in result.stderr
    assert not store.runs.list(workflow_id)


def test_untrusted_schedule_refuses_and_requests_notification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_id = install_fixture("scheduled_daily.json")
    store = WorkflowStore()
    store.update_fields(workflow_id, trust=Trust.UNTRUSTED)
    notifications: list[tuple[Workflow, RunRecord]] = []

    def notify(workflow: Workflow, record: RunRecord) -> bool:
        notifications.append((workflow, record))
        return True

    monkeypatch.setattr(cli, "send_run_failed", notify)
    assert cli.main(["run", workflow_id, "--trigger", "Schedule"]) == 6
    record = store.runs.list(workflow_id)[0]
    assert record.reason is Reason.NEEDS_REVIEW
    assert [(workflow.id, run.run_id) for workflow, run in notifications] == [
        (workflow_id, record.run_id)
    ]


def test_overlapping_schedule_exits_7_and_records_one_skip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_id = install_fixture("scheduled_daily.json")
    store = WorkflowStore()
    end = datetime(2026, 12, 10, 8, 1, tzinfo=UTC)
    ScheduleStateStore().write(
        workflow_id, ScheduleState(end - timedelta(minutes=2), end)
    )
    monkeypatch.setattr(launch, "now", lambda: end + timedelta(seconds=1))

    def next_eight(
        expression: str, iterations: int, base: datetime | None = None
    ) -> systemd.CalendarResult:
        assert base is not None
        at = base.replace(hour=8, minute=0, second=0)
        if at <= base:
            at += timedelta(days=1)
        return systemd.CalendarResult(True, None, expression, (at,))

    monkeypatch.setattr(systemd, "analyze_calendar", next_eight)
    assert cli.main(["run", workflow_id, "--trigger", "Schedule"]) == 7
    (record,) = store.runs.list(workflow_id)
    assert record.result is RunResult.SKIPPED
    assert record.reason is Reason.ALREADY_RUNNING
