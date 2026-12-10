"""Spec 007 EventSettings, Event, Condition, and shared automatic trigger options."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import time
from enum import StrEnum, auto
from typing import Any, Literal

from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.triggers.schedule import Weekday


class EventKind(StrEnum):
    BATTERY_BELOW = auto()
    BATTERY_ABOVE = auto()
    CHARGER_CONNECTED = auto()
    CHARGER_DISCONNECTED = auto()
    IDLE = auto()
    BACK_FROM_IDLE = auto()
    WAKE = auto()
    SESSION_STARTED = auto()
    APP_OPENED = auto()
    APP_CLOSED = auto()
    GAME_STARTED = auto()
    GAME_CLOSED = auto()
    NETWORK_CONNECTED = auto()
    NETWORK_DISCONNECTED = auto()
    WIFI_JOINED = auto()
    WIFI_LEFT = auto()
    STORAGE_CONNECTED = auto()
    STORAGE_REMOVED = auto()
    BLUETOOTH_CONNECTED = auto()
    BLUETOOTH_DISCONNECTED = auto()


class ConditionKind(StrEnum):
    PLUGGED_IN = auto()
    ON_BATTERY = auto()
    BATTERY_AT_LEAST = auto()
    BATTERY_BELOW = auto()
    TIME_BETWEEN = auto()
    WEEKDAYS = auto()
    NETWORK_CONNECTED = auto()
    ON_WIFI = auto()
    NOT_METERED = auto()
    USER_IDLE = auto()
    USER_ACTIVE = auto()
    APP_RUNNING = auto()
    APP_NOT_RUNNING = auto()
    GAME_RUNNING = auto()
    NO_GAME_RUNNING = auto()
    DESKTOP_MODE = auto()
    GAMING_MODE = auto()


@dataclass(frozen=True)
class DriveRef:
    uuid: str
    label: str


@dataclass(frozen=True)
class DeviceRef:
    address: str
    name: str


@dataclass(frozen=True)
class EventSpec:
    kind: EventKind
    percent: int | None = None
    minutes: int | None = None
    ignore_inhibitors: bool = False
    session: Literal["desktop", "gaming"] | None = None
    app_id: str | None = None
    app_name: str | None = None
    game_id: str | None = None
    game_name: str | None = None
    network: str | None = None
    drive: DriveRef | None = None
    device: DeviceRef | None = None


@dataclass(frozen=True)
class EventSettings:
    events: tuple[EventSpec, ...]
    if_running: Literal["skip", "queue"] = "skip"
    cooldown_minutes: int = 0


@dataclass(frozen=True)
class ConditionSpec:
    kind: ConditionKind
    percent: int | None = None
    minutes: int | None = None
    app_id: str | None = None
    app_name: str | None = None
    game_id: str | None = None
    game_name: str | None = None
    network: str | None = None
    start: time | None = None
    end: time | None = None
    days: tuple[Weekday, ...] = ()


@dataclass(frozen=True)
class AutomaticOptions:
    conditions: tuple[ConditionSpec, ...] = ()
    ask_before_running: bool = False
    notify_when_run: bool = False


def default_event_settings(caps: Capabilities) -> EventSettings:
    event = (
        EventSpec(EventKind.BATTERY_BELOW, percent=20)
        if caps.has_battery
        else EventSpec(EventKind.NETWORK_CONNECTED)
    )
    return EventSettings((event,))


def _parse_event(raw: Mapping[str, Any]) -> EventSpec:
    fields = dict(raw)
    fields["kind"] = EventKind(fields["kind"])
    if "drive" in fields:
        fields["drive"] = DriveRef(**fields["drive"])
    if "device" in fields:
        fields["device"] = DeviceRef(**fields["device"])
    return EventSpec(**fields)


def parse_event_settings(raw: Mapping[str, Any]) -> EventSettings:
    """Read EventSettings from a schema-validated workflow."""
    return EventSettings(
        tuple(_parse_event(event) for event in raw["events"]),
        raw["if_running"],
        raw["cooldown_minutes"],
    )


def _parse_condition(raw: Mapping[str, Any]) -> ConditionSpec:
    fields = dict(raw)
    fields["kind"] = ConditionKind(fields["kind"])
    for name in ("start", "end"):
        if name in fields:
            fields[name] = time.fromisoformat(fields[name])
    if "days" in fields:
        days = [Weekday(day) for day in fields["days"]]
        fields["days"] = tuple(sorted(days, key=list(Weekday).index))
    return ConditionSpec(**fields)


def parse_options(trigger: Mapping[str, Any]) -> AutomaticOptions:
    """Read shared options from the trigger object of a schema-validated workflow."""
    return AutomaticOptions(
        tuple(
            _parse_condition(condition) for condition in trigger.get("conditions", ())
        ),
        trigger.get("ask_before_running", False),
        trigger.get("notify_when_run", False),
    )


def _serialize_event(event: EventSpec) -> dict[str, Any]:
    raw = {key: value for key, value in asdict(event).items() if value is not None}
    raw["kind"] = event.kind.value
    if not event.ignore_inhibitors:
        del raw["ignore_inhibitors"]
    return raw


def serialize_event_settings(settings: EventSettings) -> dict[str, Any]:
    return {
        "events": [_serialize_event(event) for event in settings.events],
        "if_running": settings.if_running,
        "cooldown_minutes": settings.cooldown_minutes,
    }


def _serialize_condition(condition: ConditionSpec) -> dict[str, Any]:
    raw = {key: value for key, value in asdict(condition).items() if value is not None}
    raw["kind"] = condition.kind.value
    for name in ("start", "end"):
        if name in raw:
            raw[name] = raw[name].isoformat(timespec="minutes")
    if condition.days:
        raw["days"] = [
            day.value for day in sorted(condition.days, key=list(Weekday).index)
        ]
    else:
        del raw["days"]
    return raw


def serialize_options(options: AutomaticOptions) -> dict[str, Any]:
    return {
        "conditions": [
            _serialize_condition(condition) for condition in options.conditions
        ],
        "ask_before_running": options.ask_before_running,
        "notify_when_run": options.notify_when_run,
    }
