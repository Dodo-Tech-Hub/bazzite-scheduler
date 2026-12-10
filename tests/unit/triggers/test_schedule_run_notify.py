"""Failure alerts never change a scheduled run's recorded outcome."""

import pytest

from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import (
    RunRecord,
    RunResult,
    TriggerSettings,
    Workflow,
)
from bazzite_scheduler.triggers import schedule_run
from tests.unit.builders import make_record, make_workflow


@pytest.mark.parametrize(
    ("result", "enabled", "sends"),
    [
        (RunResult.FAILED, True, True),
        (RunResult.FAILED, False, False),
        (RunResult.SKIPPED, True, False),
        (RunResult.SUCCEEDED, True, False),
    ],
)
def test_after_run_notification(
    monkeypatch: pytest.MonkeyPatch, result: RunResult, enabled: bool, sends: bool
) -> None:
    hits: list[tuple[Workflow, RunRecord]] = []

    def send(workflow: Workflow, record: RunRecord) -> bool:
        hits.append((workflow, record))
        return False

    monkeypatch.setattr(schedule_run, "send_run_failed", send)
    workflow = make_workflow(trigger=TriggerSettings(notify_on_failure=enabled))
    record = make_record(workflow.id, result=result)
    exit_code = 1 if result is RunResult.FAILED else 0
    outcome = RunOutcome(record, None, exit_code)

    assert schedule_run.ScheduleRunHooks().after_run(workflow, outcome) is False
    assert hits == ([(workflow, record)] if sends else [])
    assert outcome.record is record
    assert outcome.exit_code == exit_code
