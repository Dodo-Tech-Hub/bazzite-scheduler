"""Event editor defaults, groups, and edits without GTK."""

from collections.abc import Sequence
from dataclasses import replace

from bazzite_scheduler.engine.model import TriggerSettings
from bazzite_scheduler.triggers.event_model import (
    EventKind,
    EventSettings,
    EventSpec,
    can_watch,
    default_event_settings,
    parse_event_settings,
    serialize_event_settings,
)
from bazzite_scheduler.triggers.probes import Capabilities

PERCENTAGES = tuple(range(5, 100, 5))
IDLE_MINUTES = (1, 2, 5, 10, 15, 30, 60)
COOLDOWNS = (0, 1, 5, 10, 30, 60)
MAX_EVENTS = 10

EVENT_GROUPS = (
    (
        "Power",
        (
            (EventKind.BATTERY_BELOW, "Battery falls below"),
            (EventKind.BATTERY_ABOVE, "Battery rises above"),
            (EventKind.CHARGER_CONNECTED, "Charger connected"),
            (EventKind.CHARGER_DISCONNECTED, "Charger disconnected"),
        ),
    ),
    (
        "Activity",
        (
            (EventKind.IDLE, "Idle for"),
            (EventKind.BACK_FROM_IDLE, "Back from idle"),
        ),
    ),
    (
        "Sleep and sessions",
        (
            (EventKind.WAKE, "Wake from sleep"),
            (EventKind.SESSION_STARTED, "Session started"),
        ),
    ),
    (
        "Apps and games",
        (
            (EventKind.APP_OPENED, "App opened"),
            (EventKind.APP_CLOSED, "App closed"),
            (EventKind.GAME_STARTED, "Game started"),
            (EventKind.GAME_CLOSED, "Game closed"),
        ),
    ),
    (
        "Network",
        (
            (EventKind.NETWORK_CONNECTED, "Network connected"),
            (EventKind.NETWORK_DISCONNECTED, "Network disconnected"),
            (EventKind.WIFI_JOINED, "Wi-Fi joined"),
            (EventKind.WIFI_LEFT, "Wi-Fi left"),
        ),
    ),
    (
        "Devices",
        (
            (EventKind.STORAGE_CONNECTED, "Storage connected"),
            (EventKind.STORAGE_REMOVED, "Storage removed"),
            (EventKind.BLUETOOTH_CONNECTED, "Bluetooth device connected"),
            (EventKind.BLUETOOTH_DISCONNECTED, "Bluetooth device disconnected"),
        ),
    ),
)


def default_event(kind: EventKind) -> EventSpec:
    match kind:
        case EventKind.BATTERY_BELOW:
            return EventSpec(kind, percent=20)
        case EventKind.BATTERY_ABOVE:
            return EventSpec(kind, percent=80)
        case EventKind.IDLE:
            return EventSpec(kind, minutes=15)
        case EventKind.BACK_FROM_IDLE:
            return EventSpec(kind, minutes=5)
        case EventKind.SESSION_STARTED:
            return EventSpec(kind, session="desktop")
        case _:
            return EventSpec(kind)


def settings_for(trigger: TriggerSettings, caps: Capabilities) -> EventSettings:
    raw = trigger.extra.get("event")
    return (
        parse_event_settings(raw) if raw is not None else default_event_settings(caps)
    )


def with_settings(trigger: TriggerSettings, settings: EventSettings) -> TriggerSettings:
    return replace(
        trigger, extra={**trigger.extra, "event": serialize_event_settings(settings)}
    )


def add_event(settings: EventSettings, kind: EventKind) -> EventSettings:
    if len(settings.events) >= MAX_EVENTS:
        return settings
    return replace(settings, events=(*settings.events, default_event(kind)))


def remove_event(settings: EventSettings, index: int) -> EventSettings:
    if len(settings.events) == 1:
        return settings
    return replace(
        settings, events=settings.events[:index] + settings.events[index + 1 :]
    )


def capability_note(event: EventSpec, caps: Capabilities) -> str | None:
    if can_watch(event.kind, caps):
        return None
    match event.kind:
        case EventKind.IDLE | EventKind.BACK_FROM_IDLE:
            return (
                "Does not work in Gaming Mode"
                if caps.session == "gaming"
                else "Does not work on this desktop"
            )
        case EventKind.WIFI_JOINED | EventKind.WIFI_LEFT:
            return "This computer has no Wi-Fi adapter"
        case EventKind.BLUETOOTH_CONNECTED | EventKind.BLUETOOTH_DISCONNECTED:
            return "This computer has no Bluetooth adapter"
        case EventKind.GAME_STARTED | EventKind.GAME_CLOSED:
            return "Steam is not installed"
        case _:
            return "This computer has no battery"


def missing_choice_note(
    kind: EventKind,
    identifier: str,
    available: Sequence[tuple[str, str]],
) -> str | None:
    if any(identifier == item_id for item_id, _ in available):
        return None
    match kind:
        case EventKind.GAME_STARTED | EventKind.GAME_CLOSED:
            return "Not installed"
        case (
            EventKind.STORAGE_CONNECTED
            | EventKind.STORAGE_REMOVED
            | EventKind.BLUETOOTH_CONNECTED
            | EventKind.BLUETOOTH_DISCONNECTED
        ):
            return "Not found on this computer"
        case _:
            return None
