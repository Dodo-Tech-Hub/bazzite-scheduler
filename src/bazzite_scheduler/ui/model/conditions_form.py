"""Shared condition controls and validation without GTK."""

import re
from dataclasses import replace
from datetime import time

from bazzite_scheduler.triggers.event_model import (
    AutomaticOptions,
    ConditionKind,
    ConditionSpec,
)
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.triggers.schedule import Weekday

MAX_CONDITIONS = 10
AUTOMATIC_SWITCHES = (
    ("ask_before_running", "Ask before running"),
    ("notify_when_run", "Notify when run"),
)
TITLE = "Only if all of these are true"
OVERNIGHT_DAYS = (
    "For an overnight time window, days refer to the date when the trigger fires."
)
GROUPS = (
    (
        "Power",
        (
            (ConditionKind.PLUGGED_IN, "Plugged in"),
            (ConditionKind.ON_BATTERY, "On battery"),
            (ConditionKind.BATTERY_AT_LEAST, "Battery at least"),
            (ConditionKind.BATTERY_BELOW, "Battery below"),
        ),
    ),
    (
        "Time",
        (
            (ConditionKind.TIME_BETWEEN, "Between"),
            (ConditionKind.WEEKDAYS, "On these days"),
        ),
    ),
    (
        "Network",
        (
            (ConditionKind.NETWORK_CONNECTED, "Connected to a network"),
            (ConditionKind.ON_WIFI, "On Wi-Fi"),
            (ConditionKind.NOT_METERED, "Not on a metered connection"),
        ),
    ),
    (
        "Activity",
        (
            (ConditionKind.USER_IDLE, "Idle for at least"),
            (ConditionKind.USER_ACTIVE, "User is active"),
        ),
    ),
    (
        "Apps and games",
        (
            (ConditionKind.APP_RUNNING, "App is running"),
            (ConditionKind.APP_NOT_RUNNING, "App is not running"),
            (ConditionKind.GAME_RUNNING, "Game is running"),
            (ConditionKind.NO_GAME_RUNNING, "No game is running"),
        ),
    ),
    (
        "Session",
        (
            (ConditionKind.DESKTOP_MODE, "In Desktop Mode"),
            (ConditionKind.GAMING_MODE, "In Gaming Mode"),
        ),
    ),
)
_CLOCK = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


def default_condition(kind: ConditionKind) -> ConditionSpec:
    match kind:
        case ConditionKind.BATTERY_AT_LEAST | ConditionKind.BATTERY_BELOW:
            return ConditionSpec(kind, percent=20)
        case ConditionKind.TIME_BETWEEN:
            return ConditionSpec(kind, start=time(8), end=time(17))
        case ConditionKind.WEEKDAYS:
            return ConditionSpec(kind, days=tuple(Weekday)[:5])
        case ConditionKind.USER_IDLE:
            return ConditionSpec(kind, minutes=5)
        case _:
            return ConditionSpec(kind)


def add_condition(options: AutomaticOptions, kind: ConditionKind) -> AutomaticOptions:
    if len(options.conditions) >= MAX_CONDITIONS:
        return options
    return replace(options, conditions=(*options.conditions, default_condition(kind)))


def remove_condition(options: AutomaticOptions, index: int) -> AutomaticOptions:
    return replace(
        options, conditions=options.conditions[:index] + options.conditions[index + 1 :]
    )


def change_condition(
    options: AutomaticOptions, index: int, condition: ConditionSpec
) -> AutomaticOptions:
    return replace(
        options,
        conditions=(
            *options.conditions[:index],
            condition,
            *options.conditions[index + 1 :],
        ),
    )


def with_day(condition: ConditionSpec, day: Weekday, active: bool) -> ConditionSpec:
    chosen = set(condition.days)
    if active:
        chosen.add(day)
    else:
        chosen.discard(day)
    return (
        replace(condition, days=tuple(day for day in Weekday if day in chosen))
        if chosen
        else condition
    )


def with_times(condition: ConditionSpec, start: str, end: str) -> ConditionSpec | None:
    if not _CLOCK.fullmatch(start) or not _CLOCK.fullmatch(end) or start == end:
        return None
    return replace(
        condition, start=time.fromisoformat(start), end=time.fromisoformat(end)
    )


def overnight_days_note(options: AutomaticOptions) -> str | None:
    has_days = any(
        condition.kind is ConditionKind.WEEKDAYS for condition in options.conditions
    )
    overnight = any(
        condition.start is not None
        and condition.end is not None
        and condition.start > condition.end
        for condition in options.conditions
        if condition.kind is ConditionKind.TIME_BETWEEN
    )
    return OVERNIGHT_DAYS if has_days and overnight else None


def capability_note(condition: ConditionSpec, caps: Capabilities) -> str | None:
    match condition.kind:
        case (
            ConditionKind.PLUGGED_IN
            | ConditionKind.ON_BATTERY
            | ConditionKind.BATTERY_AT_LEAST
            | ConditionKind.BATTERY_BELOW
        ):
            unavailable = not caps.has_battery
        case ConditionKind.ON_WIFI:
            unavailable = not caps.has_wifi
        case ConditionKind.USER_IDLE | ConditionKind.USER_ACTIVE:
            unavailable = caps.idle_source == "none"
        case ConditionKind.GAME_RUNNING | ConditionKind.NO_GAME_RUNNING:
            unavailable = not caps.has_steam
        case _:
            unavailable = False
    return "Cannot be checked on this computer" if unavailable else None
