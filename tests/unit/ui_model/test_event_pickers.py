"""Event picker inventories and saved selections are independent of GTK."""

from pathlib import Path

import pytest

from bazzite_scheduler.actions.apps import InstalledApp
from bazzite_scheduler.triggers import probes, steam
from bazzite_scheduler.triggers.event_model import (
    DeviceRef,
    DriveRef,
    EventKind,
    EventSpec,
)
from bazzite_scheduler.triggers.probes import BluetoothDevice
from bazzite_scheduler.triggers.steam import SteamGame
from bazzite_scheduler.ui.model import event_pickers as picker


def test_inventory_choices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        picker, "installed_apps", lambda: [InstalledApp("app.desktop", "App", "")]
    )
    monkeypatch.setattr(
        steam, "installed_games", lambda home, media: [SteamGame("42", "Game")]
    )
    monkeypatch.setattr(probes, "known_wifi_networks", lambda: ["Home"])
    monkeypatch.setattr(
        probes,
        "drive_ids",
        lambda: {
            Path("/media/backup"): DriveRef("uuid", "Backup"),
            Path("/media/other"): DriveRef("uuid", "Backup"),
            Path("/media/unlabelled"): DriveRef("other", ""),
        },
    )
    monkeypatch.setattr(
        probes,
        "bluetooth_devices",
        lambda: [
            BluetoothDevice("a", "Paired", True, False),
            BluetoothDevice("b", "Unpaired", False, True),
        ],
    )
    assert picker.choices_for(EventKind.APP_OPENED) == (("app", "App"),)
    assert picker.choices_for(EventKind.APP_CLOSED) == (("app", "App"),)
    assert picker.choices_for(EventKind.GAME_STARTED) == (("42", "Game"),)
    assert picker.choices_for(EventKind.GAME_CLOSED) == (("42", "Game"),)
    assert picker.choices_for(EventKind.WIFI_JOINED) == (("Home", "Home"),)
    assert picker.choices_for(EventKind.WIFI_LEFT) == (("Home", "Home"),)
    for kind in (EventKind.STORAGE_CONNECTED, EventKind.STORAGE_REMOVED):
        assert picker.choices_for(kind) == (("other", "unlabelled"), ("uuid", "Backup"))
    for kind in (EventKind.BLUETOOTH_CONNECTED, EventKind.BLUETOOTH_DISCONNECTED):
        assert picker.choices_for(kind) == (("a", "Paired"),)
    assert picker.choices_for(EventKind.WAKE) == ()


@pytest.mark.parametrize(
    ("kind", "selected"),
    [
        (
            EventKind.APP_OPENED,
            EventSpec(EventKind.APP_OPENED, app_id="id", app_name="Name"),
        ),
        (
            EventKind.GAME_CLOSED,
            EventSpec(EventKind.GAME_CLOSED, game_id="id", game_name="Name"),
        ),
        (EventKind.WIFI_LEFT, EventSpec(EventKind.WIFI_LEFT, network="Name")),
        (
            EventKind.STORAGE_REMOVED,
            EventSpec(EventKind.STORAGE_REMOVED, drive=DriveRef("id", "Name")),
        ),
        (
            EventKind.BLUETOOTH_CONNECTED,
            EventSpec(EventKind.BLUETOOTH_CONNECTED, device=DeviceRef("id", "Name")),
        ),
    ],
)
def test_selection_and_any(kind: EventKind, selected: EventSpec) -> None:
    assert picker.choose_value(EventSpec(kind), ("id", "Name")) == selected
    assert picker.choose_value(selected, None) == EventSpec(kind)


def test_saved_selection_remains_visible_and_any_is_optional() -> None:
    saved = ("saved", "Old name")
    assert picker.picker_choices([("other", "Other")], saved, include_any=True) == [
        None,
        ("other", "Other"),
        saved,
    ]
    assert picker.picker_choices([("saved", "New name")], saved, include_any=False) == [
        ("saved", "New name")
    ]
