"""Shared automatic options retain their defaults and saved values."""

import pytest

from bazzite_scheduler.engine.model import Trust, WorkflowType
from bazzite_scheduler.triggers import probes
from bazzite_scheduler.triggers.event_model import (
    AutomaticOptions,
    parse_options,
    serialize_options,
)
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.ui.model.conditions_form import AUTOMATIC_SWITCHES
from bazzite_scheduler.ui.model.document import trigger_defaults
from bazzite_scheduler.ui.model.event_form import COOLDOWNS, settings_for


@pytest.mark.parametrize("workflow_type", [WorkflowType.EVENT, WorkflowType.SCHEDULED])
def test_automatic_options_default_off_and_round_trip(
    workflow_type: WorkflowType, monkeypatch: pytest.MonkeyPatch
) -> None:
    caps = Capabilities(False, False, False, False, "none", "desktop")
    monkeypatch.setattr(probes, "capabilities", lambda: caps)
    trigger = trigger_defaults(workflow_type, Trust.TRUSTED)
    assert parse_options(trigger.extra) == AutomaticOptions()
    assert AUTOMATIC_SWITCHES == (
        ("ask_before_running", "Ask before running"),
        ("notify_when_run", "Notify when run"),
    )
    options = AutomaticOptions(ask_before_running=True, notify_when_run=True)
    assert parse_options(serialize_options(options)) == options
    if workflow_type is WorkflowType.EVENT:
        assert settings_for(trigger, caps).cooldown_minutes == 0
    else:
        assert "event" not in trigger.extra


def test_event_cooldown_choices() -> None:
    assert COOLDOWNS == (0, 1, 5, 10, 30, 60)
