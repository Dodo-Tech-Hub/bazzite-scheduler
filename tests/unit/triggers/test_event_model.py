"""Event defaults, trigger options, and the v1 JSON representation."""

import json
from datetime import time
from pathlib import Path

import pytest

from bazzite_scheduler.triggers.event_model import (
    AutomaticOptions,
    ConditionKind,
    ConditionSpec,
    EventKind,
    EventSettings,
    EventSpec,
    default_event_settings,
    parse_event_settings,
    parse_options,
    serialize_event_settings,
    serialize_options,
)
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.triggers.schedule import Weekday

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "workflows" / "v1"


@pytest.mark.parametrize(
    ("battery", "event"),
    [
        (True, EventSpec(EventKind.BATTERY_BELOW, percent=20)),
        (False, EventSpec(EventKind.NETWORK_CONNECTED)),
    ],
)
def test_new_workflow_defaults(battery: bool, event: EventSpec) -> None:
    caps = Capabilities(battery, False, False, False, "none", "desktop")
    assert default_event_settings(caps) == EventSettings((event,), "skip", 0)


def test_event_settings_round_trip_all_event_kinds() -> None:
    kinds: set[EventKind] = set()
    for name in ("event_all_kinds", "event_all_kinds_2"):
        data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
        raw = data["trigger"]["event"]
        settings = parse_event_settings(raw)
        kinds.update(event.kind for event in settings.events)
        assert serialize_event_settings(settings) == raw
    assert kinds == set(EventKind)


def test_queue_settings_without_optional_fields() -> None:
    raw = {
        "events": [{"kind": "wifi_joined"}],
        "if_running": "queue",
        "cooldown_minutes": 5,
    }
    settings = parse_event_settings(raw)
    assert settings == EventSettings((EventSpec(EventKind.WIFI_JOINED),), "queue", 5)
    assert serialize_event_settings(settings) == raw


def test_condition_options_defaults_and_round_trip() -> None:
    assert parse_options({}) == AutomaticOptions()
    days = ["sun", "mon"]
    raw = {
        "conditions": [
            {"kind": "time_between", "start": "22:30", "end": "07:00"},
            {"kind": "weekdays", "days": days},
        ],
        "ask_before_running": True,
        "notify_when_run": True,
    }
    options = parse_options(raw)
    assert options == AutomaticOptions(
        (
            ConditionSpec(ConditionKind.TIME_BETWEEN, start=time(22, 30), end=time(7)),
            ConditionSpec(ConditionKind.WEEKDAYS, days=(Weekday.MON, Weekday.SUN)),
        ),
        True,
        True,
    )
    days.reverse()
    assert serialize_options(options) == raw
