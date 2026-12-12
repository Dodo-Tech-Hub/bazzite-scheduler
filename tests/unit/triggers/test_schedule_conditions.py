"""Scheduled conditions run before actions and leave an ordinary skipped record."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.launch import start_run
from bazzite_scheduler.engine.model import ActionOutcome, Reason, RunResult, Trigger
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import TYPE_RULES, probes, schedule_run
from bazzite_scheduler.triggers.power import PowerState
from bazzite_scheduler.triggers.probes import Capabilities
from tests.unit.builders import make_action
from tests.unit.fake_actions import make_definition, make_registry

FIXTURE = Path("tests/fixtures/workflows/v1/scheduled_with_conditions.json")


def test_schedule_skips_on_battery_without_starting_or_notifying(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = WorkflowStore()
    workflow = store.load_path(FIXTURE)
    workflow = replace(workflow, actions=(make_action("test.fake"),))
    store.save(workflow)
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: Capabilities(True, False, False, False, "none", "desktop"),
    )
    monkeypatch.setattr(
        "bazzite_scheduler.triggers.conditions.power_state",
        lambda: PowerState(True, False, 50),
    )
    sent: list[Sequence[object]] = []
    monkeypatch.setattr(
        schedule_run, "send_run_failed", lambda *args: sent.append(args)
    )

    outcome = start_run(
        workflow.id,
        registry=make_registry(make_definition()),
        trigger=Trigger.SCHEDULE,
        hooks=schedule_run.ScheduleRunHooks(),
        types=TYPE_RULES,
    )

    assert outcome.exit_code == 0
    assert outcome.record is not None
    assert outcome.record.result is RunResult.SKIPPED
    assert outcome.record.reason is Reason.CONDITIONS_NOT_MET
    assert outcome.record.message == "Conditions not met: Plugged in"
    assert outcome.record.actions[0].outcome is ActionOutcome.NOT_RUN
    assert sent == []
    assert schedule_run.ScheduleRunHooks().state.read(workflow.id).last_start is None


def test_disabled_schedule_does_not_check_conditions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bazzite_scheduler.engine.hooks import Quiet
    from bazzite_scheduler.engine.model import NO_ITEMS

    workflow = WorkflowStore().load_path(FIXTURE)
    workflow = replace(workflow, trigger=replace(workflow.trigger, enabled=False))

    def unexpected_capabilities() -> Capabilities:
        raise AssertionError("Inactive schedules must not evaluate conditions")

    monkeypatch.setattr(probes, "capabilities", unexpected_capabilities)
    decision = schedule_run.ScheduleRunHooks().before_start(
        workflow, NO_ITEMS, datetime.now(UTC)
    )
    assert isinstance(decision, Quiet)
