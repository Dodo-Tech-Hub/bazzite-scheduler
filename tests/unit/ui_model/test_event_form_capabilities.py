"""Event form choices and capability-dependent validation without GTK."""

from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.engine.checks import IssueCode
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers.event_model import (
    DeviceRef,
    DriveRef,
    EventKind,
    EventSettings,
    check,
    event_label,
    parse_event_settings,
    serialize_event_settings,
)
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.ui.model import event_form as form

CAPS = Capabilities(False, False, False, False, "none", "desktop")


@pytest.mark.parametrize(
    "kind",
    [
        EventKind.BATTERY_BELOW,
        EventKind.BATTERY_ABOVE,
        EventKind.CHARGER_CONNECTED,
        EventKind.CHARGER_DISCONNECTED,
    ],
)
def test_power_capability_and_thresholds(kind: EventKind) -> None:
    assert tuple(range(5, 100, 5)) == form.PERCENTAGES
    assert (
        form.capability_note(form.default_event(kind), CAPS)
        == "This computer has no battery"
    )
    assert (
        form.capability_note(form.default_event(kind), replace(CAPS, has_battery=True))
        is None
    )


def test_no_working_event_blocks_enabling_but_mixed_events_work() -> None:
    workflow = WorkflowStore().load_path(
        Path("tests/fixtures/workflows/v1/event_battery.json")
    )
    assert [issue.code for issue in check(workflow, CAPS)] == [
        IssueCode.NO_WORKING_EVENT
    ]
    settings = form.settings_for(workflow.trigger, CAPS)
    trigger = form.with_settings(
        workflow.trigger, form.add_event(settings, EventKind.WAKE)
    )
    assert check(replace(workflow, trigger=trigger), CAPS) == []


def test_idle_choices_defaults_and_inhibitor_round_trip() -> None:
    assert form.IDLE_MINUTES == (1, 2, 5, 10, 15, 30, 60)
    assert form.default_event(EventKind.IDLE).minutes == 15
    assert form.default_event(EventKind.BACK_FROM_IDLE).minutes == 5
    idle = replace(form.default_event(EventKind.IDLE), ignore_inhibitors=True)
    settings = EventSettings((idle,))
    assert parse_event_settings(serialize_event_settings(settings)) == settings
    for kind in (EventKind.IDLE, EventKind.BACK_FROM_IDLE):
        event = form.default_event(kind)
        assert form.capability_note(event, CAPS) == "Does not work on this desktop"
        assert (
            form.capability_note(event, replace(CAPS, session="gaming"))
            == "Does not work in Gaming Mode"
        )
        assert form.capability_note(event, replace(CAPS, idle_source="gnome")) is None


@pytest.mark.parametrize("kind", [EventKind.GAME_STARTED, EventKind.GAME_CLOSED])
def test_game_choices_and_missing_steam(kind: EventKind) -> None:
    event = form.default_event(kind)
    assert "Any game" in event_label(event)
    assert form.capability_note(event, CAPS) == "Steam is not installed"
    assert form.capability_note(event, replace(CAPS, has_steam=True)) is None
    saved = replace(event, game_id="42", game_name="Saved game")
    assert parse_event_settings(
        serialize_event_settings(EventSettings((saved,)))
    ).events == (saved,)
    assert (
        form.missing_choice_note(kind, "42", [("43", "Saved game")]) == "Not installed"
    )


@pytest.mark.parametrize(
    ("kind", "field", "value", "label"),
    [
        (EventKind.STORAGE_CONNECTED, "drive", DriveRef("uuid", "Backup"), "Any drive"),
        (EventKind.STORAGE_REMOVED, "drive", DriveRef("uuid", "Backup"), "Any drive"),
        (
            EventKind.BLUETOOTH_CONNECTED,
            "device",
            DeviceRef("address", "Headset"),
            "Any device",
        ),
        (
            EventKind.BLUETOOTH_DISCONNECTED,
            "device",
            DeviceRef("address", "Headset"),
            "Any device",
        ),
    ],
)
def test_device_choices_preserve_saved_identifiers(
    kind: EventKind, field: str, value: DriveRef | DeviceRef, label: str
) -> None:
    event = form.default_event(kind)
    assert label in event_label(event)
    if isinstance(value, DriveRef):
        assert field == "drive"
        saved = replace(event, drive=value)
    else:
        assert field == "device"
        saved = replace(event, device=value)
    assert parse_event_settings(
        serialize_event_settings(EventSettings((saved,)))
    ).events == (saved,)
    identifier = value.uuid if isinstance(value, DriveRef) else value.address
    assert (
        form.missing_choice_note(kind, identifier, []) == "Not found on this computer"
    )
    assert form.missing_choice_note(kind, identifier, [(identifier, "Renamed")]) is None


@pytest.mark.parametrize("kind", [EventKind.WIFI_JOINED, EventKind.WIFI_LEFT])
def test_wifi_choices_and_capability(kind: EventKind) -> None:
    event = form.default_event(kind)
    assert "Any Wi-Fi" in event_label(event)
    assert form.capability_note(event, CAPS) == "This computer has no Wi-Fi adapter"
    assert form.capability_note(event, replace(CAPS, has_wifi=True)) is None
    assert "Home" in event_label(replace(event, network="Home"))


def test_bluetooth_capability_and_session_labels() -> None:
    for kind in (EventKind.BLUETOOTH_CONNECTED, EventKind.BLUETOOTH_DISCONNECTED):
        event = form.default_event(kind)
        assert (
            form.capability_note(event, CAPS)
            == "This computer has no Bluetooth adapter"
        )
        assert form.capability_note(event, replace(CAPS, has_bluetooth=True)) is None
    event = form.default_event(EventKind.SESSION_STARTED)
    assert "Desktop Mode" in event_label(event)
    assert "Gaming Mode" in event_label(replace(event, session="gaming"))
