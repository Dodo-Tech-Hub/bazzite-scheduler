"""Schedule eligibility is checked before pre-run and locking."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.hooks import Quiet, Skip
from bazzite_scheduler.engine.launch import start_run
from bazzite_scheduler.engine.model import NO_ITEMS, Reason, RunResult, Trigger
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import TYPE_RULES, automatic, schedule_run
from tests.unit.builders import make_action
from tests.unit.fake_actions import make_definition, make_registry

NOW = datetime(2026, 12, 11, tzinfo=UTC)
FIXTURE = Path("tests/fixtures/workflows/v1/scheduled_daily.json")


def test_calendar_checks_precede_pre_run_and_skip_becomes_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = WorkflowStore()
    workflow = store.load_path(FIXTURE)
    workflow = replace(workflow, actions=(make_action("test.fake"),))
    store.save(workflow)
    calls: list[str] = []

    def calendar(*args: object) -> None:
        calls.append("calendar")
        return None

    def pre_run(*args: object, **kwargs: object) -> Skip:
        calls.append("pre_run")
        return Skip(Reason.CONDITIONS_NOT_MET, "Not ready")

    def lock(*args: object, **kwargs: object) -> None:
        raise AssertionError("Skipped runs must not acquire the run lock")

    monkeypatch.setattr(schedule_run.ScheduleRunHooks, "_calendar_decision", calendar)
    monkeypatch.setattr(automatic, "pre_run", pre_run)
    monkeypatch.setattr("bazzite_scheduler.engine.launch.RunLock.acquire", lock)
    outcome = start_run(
        workflow.id,
        registry=make_registry(make_definition()),
        trigger=Trigger.SCHEDULE,
        hooks=schedule_run.ScheduleRunHooks(),
        types=TYPE_RULES,
    )
    assert calls == ["calendar", "pre_run"]
    assert outcome.record is not None
    assert outcome.record.result is RunResult.SKIPPED
    assert outcome.record.reason is Reason.CONDITIONS_NOT_MET
    assert outcome.record.message == "Not ready"


def test_quiet_calendar_decision_prevents_pre_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    monkeypatch.setattr(
        schedule_run.ScheduleRunHooks,
        "_calendar_decision",
        lambda *args: Quiet("quiet"),
    )

    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("Quiet schedule must not evaluate pre-run")

    monkeypatch.setattr(automatic, "pre_run", unexpected)
    assert isinstance(
        schedule_run.ScheduleRunHooks().before_start(workflow, NO_ITEMS, NOW), Quiet
    )
