"""Automatic conditions are evaluated before any confirmation."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.hooks import Skip
from bazzite_scheduler.engine.model import Reason, Workflow
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import automatic, probes

FIXTURES = Path("tests/fixtures/workflows/v1")
NOW = datetime(2026, 12, 11, tzinfo=UTC)


def _with_conditions(workflow: Workflow, *, passes: bool) -> Workflow:
    extra = {
        **workflow.trigger.extra,
        "ask_before_running": True,
        "conditions": [{"kind": "desktop_mode" if passes else "gaming_mode"}],
    }
    return replace(workflow, trigger=replace(workflow.trigger, extra=extra))


def test_unmet_conditions_return_skip_before_asking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    workflow = _with_conditions(
        WorkflowStore().load_path(FIXTURES / "scheduled_with_conditions.json"),
        passes=False,
    )

    def unexpected_ask(workflow: Workflow, line: str) -> automatic.AskResult:
        raise AssertionError("Unmet conditions must skip before asking")

    assert automatic.pre_run(
        workflow, NOW, can_ask=True, trigger_line="Schedule", ask=unexpected_ask
    ) == Skip(Reason.CONDITIONS_NOT_MET, "Conditions not met: In Gaming Mode")


def test_met_conditions_can_continue_after_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    workflow = _with_conditions(
        WorkflowStore().load_path(FIXTURES / "scheduled_with_conditions.json"),
        passes=True,
    )
    assert (
        automatic.pre_run(
            workflow,
            NOW,
            can_ask=True,
            trigger_line="Schedule",
            ask=lambda *_: automatic.AskResult.RUN,
        )
        is None
    )


def test_no_conditions_or_ask_use_no_probes(monkeypatch: pytest.MonkeyPatch) -> None:
    workflow = WorkflowStore().load_path(FIXTURES / "scheduled_daily.json")

    def unexpected_capabilities() -> probes.Capabilities:
        raise AssertionError("A plain schedule does not need condition probes")

    monkeypatch.setattr(probes, "capabilities", unexpected_capabilities)
    assert (
        automatic.pre_run(workflow, NOW, can_ask=False, trigger_line="Schedule") is None
    )
