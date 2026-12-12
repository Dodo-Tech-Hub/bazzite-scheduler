"""Manual condition checks ignore automatic ask and notify options."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.hooks import RUN
from bazzite_scheduler.engine.model import NO_ITEMS
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import probes
from bazzite_scheduler.triggers.event_run import ConditionCheckHooks
from bazzite_scheduler.triggers.power import PowerState
from bazzite_scheduler.triggers.probes import Capabilities

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "workflows" / "v1"


def test_manual_condition_check_uses_no_probes_without_conditions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow = WorkflowStore().load_path(FIXTURES / "event_battery.json")
    extras = dict(workflow.trigger.extra)
    extras["ask_before_running"] = extras["notify_when_run"] = True
    workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extras))

    def unexpected_capabilities() -> Capabilities:
        raise AssertionError("No conditions should read the system")

    monkeypatch.setattr(probes, "capabilities", unexpected_capabilities)

    assert (
        ConditionCheckHooks().before_start(workflow, NO_ITEMS, datetime.now(UTC)) == RUN
    )


def test_conditions_can_pass_with_automatic_prompts_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow = WorkflowStore().load_path(FIXTURES / "scheduled_with_conditions.json")
    extras = dict(workflow.trigger.extra)
    extras["ask_before_running"] = extras["notify_when_run"] = True
    workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extras))
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: Capabilities(True, False, False, False, "none", "desktop"),
    )
    monkeypatch.setattr(
        "bazzite_scheduler.triggers.conditions.power_state",
        lambda: PowerState(True, True, 50),
    )
    assert (
        ConditionCheckHooks().before_start(workflow, NO_ITEMS, datetime.now(UTC)) == RUN
    )
