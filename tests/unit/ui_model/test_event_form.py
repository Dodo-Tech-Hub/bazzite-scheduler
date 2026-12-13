"""The Event editor groups all kinds and preserves shared trigger options."""

from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Trust, WorkflowType
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import probes
from bazzite_scheduler.triggers.event_model import EventKind, EventSettings, EventSpec
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.ui import types
from bazzite_scheduler.ui.model import event_form as form
from bazzite_scheduler.ui.model.document import ChangeType, trigger_defaults

FIXTURES = Path("tests/fixtures/workflows/v1")
CAPS = Capabilities(True, False, False, False, "none", "gaming")


def test_menu_contains_all_event_kinds_once_and_in_groups() -> None:
    kinds = [kind for _, group in form.EVENT_GROUPS for kind, _ in group]
    assert len(kinds) == len(set(kinds)) == 20
    assert set(kinds) == set(EventKind)


def test_event_list_stays_within_its_bounds() -> None:
    default = EventSettings((EventSpec(EventKind.WAKE),))
    assert form.remove_event(default, 0) == default
    full = default
    for _ in range(9):
        full = form.add_event(full, EventKind.BATTERY_ABOVE)
    assert len(full.events) == 10
    assert form.add_event(full, EventKind.IDLE) == full
    assert form.remove_event(full, 0).events[0].percent == 80


def test_defaults_and_capability_notes() -> None:
    assert form.default_event(EventKind.IDLE).minutes == 15
    assert form.default_event(EventKind.BACK_FROM_IDLE).minutes == 5
    assert (
        form.capability_note(EventSpec(EventKind.IDLE), CAPS)
        == "Does not work in Gaming Mode"
    )
    assert (
        form.capability_note(EventSpec(EventKind.WIFI_JOINED), CAPS)
        == "This computer has no Wi-Fi adapter"
    )
    assert (
        form.capability_note(EventSpec(EventKind.BLUETOOTH_CONNECTED), CAPS)
        == "This computer has no Bluetooth adapter"
    )


def test_event_type_registration_and_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probes, "capabilities", lambda: CAPS)
    assert [support.type for support in types.TYPES] == [
        WorkflowType.MANUAL,
        WorkflowType.SCHEDULED,
        WorkflowType.EVENT,
        WorkflowType.FOLDER_ACTION,
        WorkflowType.QUICK_ACTION,
        WorkflowType.APPLICATION,
    ]
    assert types.EVENT.header is not None
    assert types.EVENT.tile_summary == "Run when something happens."
    workflow = WorkflowStore().load_path(FIXTURES / "event_battery.json")
    assert types.type_status(workflow) == "When battery falls below 20%"
    trigger = trigger_defaults(WorkflowType.EVENT, Trust.UNTRUSTED)
    assert trigger.enabled is False
    assert form.settings_for(trigger, CAPS).events == (
        EventSpec(EventKind.BATTERY_BELOW, percent=20),
    )


def test_convert_preserves_shared_options_and_replaces_type_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(probes, "capabilities", lambda: CAPS)
    schedule = WorkflowStore().load_path(FIXTURES / "scheduled_with_conditions.json")
    folder = WorkflowStore().load_path(FIXTURES / "folder_action_with_conditions.json")
    registry = Registry(())
    for workflow in (schedule, folder):
        extra = {
            **workflow.trigger.extra,
            "ask_before_running": True,
            "notify_when_run": True,
        }
        workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extra))
        event = ChangeType(WorkflowType.EVENT).apply(workflow, registry)
        assert event.trigger.schedule is event.trigger.folder is None
        assert event.trigger.extra["event"]["events"] == [
            {"kind": "battery_below", "percent": 20}
        ]
        back = ChangeType(WorkflowType.SCHEDULED).apply(event, registry)
        assert back.trigger.schedule is not None
        assert "event" not in back.trigger.extra
        assert back.trigger.extra == {
            "conditions": extra["conditions"],
            "ask_before_running": True,
            "notify_when_run": True,
        }


@pytest.mark.parametrize(
    ("kind", "note"),
    [
        (EventKind.GAME_STARTED, "Not installed"),
        (EventKind.GAME_CLOSED, "Not installed"),
        (EventKind.STORAGE_CONNECTED, "Not found on this computer"),
        (EventKind.STORAGE_REMOVED, "Not found on this computer"),
        (EventKind.BLUETOOTH_CONNECTED, "Not found on this computer"),
        (EventKind.BLUETOOTH_DISCONNECTED, "Not found on this computer"),
    ],
)
def test_missing_picker_notes_compare_ids_instead_of_names(
    kind: EventKind, note: str
) -> None:
    assert (
        form.missing_choice_note(kind, "saved-id", [("other-id", "Saved name")]) == note
    )
    assert (
        form.missing_choice_note(kind, "saved-id", [("saved-id", "New name")]) is None
    )
