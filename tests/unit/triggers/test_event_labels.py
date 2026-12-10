"""Spec 007 event and condition labels for lists, run records, and review."""

from dataclasses import replace
from datetime import time
from pathlib import Path

import pytest

from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import TYPE_RULES
from bazzite_scheduler.triggers.event_model import (
    ConditionKind as C,
)
from bazzite_scheduler.triggers.event_model import (
    ConditionSpec,
    EventKind,
    EventSettings,
    EventSpec,
    condition_summary,
    event_label,
    list_summary,
    parse_event_settings,
    review_lines,
)
from bazzite_scheduler.triggers.schedule import Weekday

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "workflows" / "v1"


def test_event_labels_cover_every_kind() -> None:
    store = WorkflowStore()
    labels: dict[str, str] = {}
    for name in ("event_all_kinds", "event_all_kinds_2"):
        workflow = store.load_path(FIXTURES / f"{name}.json")
        settings = parse_event_settings(workflow.trigger.extra["event"])
        labels.update(
            (event.kind.value, event_label(event)) for event in settings.events
        )

    assert labels == {
        "battery_below": "Battery falls below 20%",
        "battery_above": "Battery rises above 80%",
        "charger_connected": "Charger connected",
        "charger_disconnected": "Charger disconnected",
        "idle": "Idle for 5 minutes",
        "back_from_idle": "Back from idle",
        "wake": "Wake from sleep",
        "session_started": "Session started: Gaming Mode",
        "app_opened": "App opened: Calculator",
        "app_closed": "App closed: Calculator",
        "game_started": "Game started: Test Game",
        "game_closed": "Game closed: Any game",
        "network_connected": "Network connected",
        "network_disconnected": "Network disconnected",
        "wifi_joined": "Wi-Fi joined: Test Wi-Fi",
        "wifi_left": "Wi-Fi left: Any Wi-Fi",
        "storage_connected": "Storage connected: Backup",
        "storage_removed": "Storage removed: Any drive",
        "bluetooth_connected": "Bluetooth device connected: Keyboard",
        "bluetooth_disconnected": "Bluetooth device disconnected: Any device",
    }


@pytest.mark.parametrize(
    ("condition", "summary"),
    [
        (ConditionSpec(C.PLUGGED_IN), "Plugged in"),
        (ConditionSpec(C.ON_BATTERY), "On battery"),
        (ConditionSpec(C.BATTERY_AT_LEAST, percent=50), "Battery at least 50%"),
        (ConditionSpec(C.BATTERY_BELOW, percent=20), "Battery below 20%"),
        (
            ConditionSpec(C.TIME_BETWEEN, start=time(22), end=time(7)),
            "Between 22:00 and 07:00",
        ),
        (
            ConditionSpec(C.WEEKDAYS, days=(Weekday.MON, Weekday.SUN)),
            "On Monday and Sunday",
        ),
        (ConditionSpec(C.NETWORK_CONNECTED), "Connected to a network"),
        (ConditionSpec(C.ON_WIFI, network="Home"), "On Wi-Fi: Home"),
        (ConditionSpec(C.ON_WIFI), "On Wi-Fi"),
        (ConditionSpec(C.NOT_METERED), "Not on a metered connection"),
        (ConditionSpec(C.USER_IDLE, minutes=5), "Idle for at least 5 minutes"),
        (ConditionSpec(C.USER_ACTIVE), "User is active"),
        (ConditionSpec(C.APP_RUNNING, app_name="Calculator"), "Calculator is running"),
        (
            ConditionSpec(C.APP_NOT_RUNNING, app_name="Calculator"),
            "Calculator is not running",
        ),
        (ConditionSpec(C.GAME_RUNNING, game_name="Test Game"), "Test Game is running"),
        (ConditionSpec(C.GAME_RUNNING), "A game is running"),
        (ConditionSpec(C.NO_GAME_RUNNING), "No game is running"),
        (ConditionSpec(C.DESKTOP_MODE), "In Desktop Mode"),
        (ConditionSpec(C.GAMING_MODE), "In Gaming Mode"),
    ],
)
def test_condition_summaries(condition: ConditionSpec, summary: str) -> None:
    assert condition_summary(condition, clock_24h=True) == summary


def test_condition_time_format_matches_schedule() -> None:
    condition = ConditionSpec(C.TIME_BETWEEN, start=time(22), end=time(7))
    assert (
        condition_summary(condition, clock_24h=False) == "Between 10:00 PM and 7:00 AM"
    )


def test_list_summary_preserves_wifi_spelling() -> None:
    settings = EventSettings(
        (
            EventSpec(EventKind.BATTERY_BELOW, percent=20),
            EventSpec(EventKind.CHARGER_CONNECTED),
        )
    )
    assert list_summary(settings) == "When battery falls below 20% or 1 more"
    assert list_summary(EventSettings((EventSpec(EventKind.WIFI_JOINED),))) == (
        "When Wi-Fi joined: Any Wi-Fi"
    )


def test_review_shows_the_events_and_conditions() -> None:
    workflow = WorkflowStore().load_path(FIXTURES / "event_battery.json")
    extra = dict(workflow.trigger.extra)
    extra["event"]["events"].append({"kind": "charger_connected"})
    extra["conditions"] = [
        {"kind": "plugged_in"},
        {"kind": "time_between", "start": "22:00", "end": "07:00"},
    ]
    workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extra))
    expected = [
        "Runs when: Battery falls below 20%, or Charger connected",
        "Only if: Plugged in and Between 22:00 and 07:00",
    ]
    assert review_lines(workflow) == expected
    assert TYPE_RULES[workflow.type].review_line(workflow) == "\n".join(expected)


def test_schedule_review_appends_conditions() -> None:
    workflow = WorkflowStore().load_path(FIXTURES / "scheduled_with_conditions.json")
    assert (
        TYPE_RULES[workflow.type].review_line(workflow)
        == "Every day at 08:00\nOnly if: Plugged in"
    )
