"""Spec 007 EventSettings, Event, Condition, and shared automatic trigger options."""

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import time
from enum import StrEnum, auto
from typing import Any, Literal

from bazzite_scheduler.engine.checks import Issue, IssueCode
from bazzite_scheduler.engine.model import Trust, Workflow, WorkflowType
from bazzite_scheduler.storage.schema import load_packaged, validate
from bazzite_scheduler.triggers import probes
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.triggers.schedule import Weekday, display_time, display_weekdays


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


_EVENT_REQUIRED = {
    EventKind.BATTERY_BELOW: ("percent",),
    EventKind.BATTERY_ABOVE: ("percent",),
    EventKind.IDLE: ("minutes",),
    EventKind.BACK_FROM_IDLE: ("minutes",),
    EventKind.SESSION_STARTED: ("session",),
    EventKind.APP_OPENED: ("app_id", "app_name"),
    EventKind.APP_CLOSED: ("app_id", "app_name"),
}
_EVENT_OPTIONAL = {
    EventKind.IDLE: ("ignore_inhibitors",),
    EventKind.GAME_STARTED: ("game_id", "game_name"),
    EventKind.GAME_CLOSED: ("game_id", "game_name"),
    EventKind.WIFI_JOINED: ("network",),
    EventKind.WIFI_LEFT: ("network",),
    EventKind.STORAGE_CONNECTED: ("drive",),
    EventKind.STORAGE_REMOVED: ("drive",),
    EventKind.BLUETOOTH_CONNECTED: ("device",),
    EventKind.BLUETOOTH_DISCONNECTED: ("device",),
}
_CONDITION_REQUIRED = {
    ConditionKind.BATTERY_AT_LEAST: ("percent",),
    ConditionKind.BATTERY_BELOW: ("percent",),
    ConditionKind.TIME_BETWEEN: ("start", "end"),
    ConditionKind.WEEKDAYS: ("days",),
    ConditionKind.USER_IDLE: ("minutes",),
    ConditionKind.APP_RUNNING: ("app_id", "app_name"),
    ConditionKind.APP_NOT_RUNNING: ("app_id", "app_name"),
}
_CONDITION_OPTIONAL = {
    ConditionKind.ON_WIFI: ("network",),
    ConditionKind.GAME_RUNNING: ("game_id", "game_name"),
}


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


def event_fingerprint(event: EventSpec) -> str:
    settings = json.dumps(asdict(event), sort_keys=True).encode("utf-8")
    return hashlib.sha256(settings).hexdigest()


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


def _fields_problem(
    raw: Mapping[str, Any], required: tuple[str, ...], optional: tuple[str, ...]
) -> str | None:
    kind = raw["kind"]
    fields = raw.keys() - {"kind"}
    if missing := set(required) - fields:
        return f'{kind} needs "{min(missing)}".'
    if unused := fields - set(required) - set(optional):
        return f'{kind} does not use "{min(unused)}".'
    if ("game_id" in fields) != ("game_name" in fields):
        return f"{kind} needs both the game ID and name when a game is selected."
    return None


def can_watch(kind: EventKind, caps: Capabilities) -> bool:
    match kind:
        case (
            EventKind.BATTERY_BELOW
            | EventKind.BATTERY_ABOVE
            | EventKind.CHARGER_CONNECTED
            | EventKind.CHARGER_DISCONNECTED
        ):
            return caps.has_battery
        case EventKind.IDLE | EventKind.BACK_FROM_IDLE:
            return caps.idle_source != "none"
        case EventKind.WIFI_JOINED | EventKind.WIFI_LEFT:
            return caps.has_wifi
        case EventKind.BLUETOOTH_CONNECTED | EventKind.BLUETOOTH_DISCONNECTED:
            return caps.has_bluetooth
        case EventKind.GAME_STARTED | EventKind.GAME_CLOSED:
            return caps.has_steam
        case _:
            return True


def check(workflow: Workflow, caps: Capabilities) -> list[Issue]:
    trigger = workflow.trigger
    extra = trigger.extra
    if (
        trigger.enabled is None
        or trigger.notify_on_failure is None
        or any(name not in extra for name in (*_AUTOMATIC_OPTION_NAMES, "event"))
    ):
        return [Issue(IssueCode.MISSING_EVENT, "Set up this workflow's event trigger.")]

    definitions = load_packaged("workflow-v1")["$defs"]
    raw_event = extra["event"]
    event_schema = {"$ref": "#/$defs/event_settings", "$defs": definitions}
    if problem := validate(raw_event, event_schema):
        return [Issue(IssueCode.BAD_EVENT, str(problem))]
    for raw in raw_event["events"]:
        kind = EventKind(raw["kind"])
        if message := _fields_problem(
            raw, _EVENT_REQUIRED.get(kind, ()), _EVENT_OPTIONAL.get(kind, ())
        ):
            return [Issue(IssueCode.BAD_EVENT, message)]

    if issues := check_automatic_options(extra):
        return issues

    if not any(can_watch(EventKind(raw["kind"]), caps) for raw in raw_event["events"]):
        return [
            Issue(
                IssueCode.NO_WORKING_EVENT,
                "None of this workflow's events can work on this computer.",
            )
        ]
    return []


_AUTOMATIC_OPTION_NAMES = ("conditions", "ask_before_running", "notify_when_run")


def check_automatic_options(extra: Mapping[str, Any]) -> list[Issue]:
    definitions = load_packaged("workflow-v1")["$defs"]
    trigger_properties = definitions["trigger"]["properties"]
    options_schema = {
        "properties": {
            name: trigger_properties[name] for name in _AUTOMATIC_OPTION_NAMES
        },
        "$defs": definitions,
    }
    if problem := validate(
        {name: extra[name] for name in _AUTOMATIC_OPTION_NAMES if name in extra},
        options_schema,
    ):
        return [Issue(IssueCode.BAD_CONDITIONS, str(problem))]
    for raw in extra.get("conditions", ()):
        condition = ConditionKind(raw["kind"])
        if message := _fields_problem(
            raw,
            _CONDITION_REQUIRED.get(condition, ()),
            _CONDITION_OPTIONAL.get(condition, ()),
        ):
            return [Issue(IssueCode.BAD_CONDITIONS, message)]
        if condition is ConditionKind.TIME_BETWEEN and raw["start"] == raw["end"]:
            return [
                Issue(IssueCode.BAD_CONDITIONS, "Pick different start and end times.")
            ]

    return []


_EVENT_LABELS = {
    EventKind.BATTERY_BELOW: "Battery falls below {percent}%",
    EventKind.BATTERY_ABOVE: "Battery rises above {percent}%",
    EventKind.CHARGER_CONNECTED: "Charger connected",
    EventKind.CHARGER_DISCONNECTED: "Charger disconnected",
    EventKind.IDLE: "Idle for {minutes} minutes",
    EventKind.BACK_FROM_IDLE: "Back from idle",
    EventKind.WAKE: "Wake from sleep",
    EventKind.SESSION_STARTED: "Session started: {session}",
    EventKind.APP_OPENED: "App opened: {app}",
    EventKind.APP_CLOSED: "App closed: {app}",
    EventKind.GAME_STARTED: "Game started: {game}",
    EventKind.GAME_CLOSED: "Game closed: {game}",
    EventKind.NETWORK_CONNECTED: "Network connected",
    EventKind.NETWORK_DISCONNECTED: "Network disconnected",
    EventKind.WIFI_JOINED: "Wi-Fi joined: {network}",
    EventKind.WIFI_LEFT: "Wi-Fi left: {network}",
    EventKind.STORAGE_CONNECTED: "Storage connected: {drive}",
    EventKind.STORAGE_REMOVED: "Storage removed: {drive}",
    EventKind.BLUETOOTH_CONNECTED: "Bluetooth device connected: {device}",
    EventKind.BLUETOOTH_DISCONNECTED: "Bluetooth device disconnected: {device}",
}
_SESSION_LABELS = {"desktop": "Desktop Mode", "gaming": "Gaming Mode"}

_CONDITION_SUMMARIES = {
    ConditionKind.PLUGGED_IN: "Plugged in",
    ConditionKind.ON_BATTERY: "On battery",
    ConditionKind.BATTERY_AT_LEAST: "Battery at least {percent}%",
    ConditionKind.BATTERY_BELOW: "Battery below {percent}%",
    ConditionKind.TIME_BETWEEN: "Between {start} and {end}",
    ConditionKind.WEEKDAYS: "On {days}",
    ConditionKind.NETWORK_CONNECTED: "Connected to a network",
    ConditionKind.ON_WIFI: "On Wi-Fi{network}",
    ConditionKind.NOT_METERED: "Not on a metered connection",
    ConditionKind.USER_IDLE: "Idle for at least {minutes} minutes",
    ConditionKind.USER_ACTIVE: "User is active",
    ConditionKind.APP_RUNNING: "{app} is running",
    ConditionKind.APP_NOT_RUNNING: "{app} is not running",
    ConditionKind.GAME_RUNNING: "{game} is running",
    ConditionKind.NO_GAME_RUNNING: "No game is running",
    ConditionKind.DESKTOP_MODE: "In Desktop Mode",
    ConditionKind.GAMING_MODE: "In Gaming Mode",
}


def event_label(event: EventSpec) -> str:
    return _EVENT_LABELS[event.kind].format(
        percent=event.percent if event.percent is not None else "?",
        minutes=event.minutes if event.minutes is not None else "?",
        session=_SESSION_LABELS.get(event.session or "", "Any session"),
        app=event.app_name or "Unknown app",
        game=event.game_name or "Any game",
        network=event.network or "Any Wi-Fi",
        drive=(event.drive.label or event.drive.uuid) if event.drive else "Any drive",
        device=(event.device.name or event.device.address)
        if event.device
        else "Any device",
    )


def condition_summary(condition: ConditionSpec, clock_24h: bool) -> str:
    return _CONDITION_SUMMARIES[condition.kind].format(
        percent=condition.percent if condition.percent is not None else "?",
        minutes=condition.minutes if condition.minutes is not None else "?",
        start=display_time(condition.start, clock_24h)
        if condition.start is not None
        else "?",
        end=display_time(condition.end, clock_24h)
        if condition.end is not None
        else "?",
        days=display_weekdays(condition.days) or "selected days",
        app=condition.app_name or "Unknown app",
        game=condition.game_name or "A game",
        network=f": {condition.network}" if condition.network else "",
    )


def list_summary(settings: EventSettings) -> str:
    if not settings.events:
        return "Event trigger needs setup."
    label = event_label(settings.events[0])
    if not label.startswith("Wi-Fi"):
        label = label[0].lower() + label[1:]
    remaining = len(settings.events) - 1
    return f"When {label}" + (f" or {remaining} more" if remaining else "")


def conditions_review_line(options: AutomaticOptions) -> str:
    if not options.conditions:
        return ""
    names = " and ".join(
        condition_summary(condition, True) for condition in options.conditions
    )
    return f"Only if: {names}"


def review_lines(workflow: Workflow) -> list[str]:
    raw = workflow.trigger.extra.get("event")
    settings = parse_event_settings(raw) if raw is not None else None
    events = [event_label(event) for event in settings.events] if settings else []
    if events:
        names = (
            f"{', '.join(events[:-1])}, or {events[-1]}"
            if len(events) > 1
            else events[0]
        )
        lines = [f"Runs when: {names}"]
    else:
        lines = ["Event trigger needs setup."]
    if conditions := conditions_review_line(parse_options(workflow.trigger.extra)):
        lines.append(conditions)
    return lines


def watchable_workflows(workflows: Iterable[Workflow]) -> list[Workflow]:
    candidates = [
        workflow
        for workflow in workflows
        if workflow.type is WorkflowType.EVENT
        and workflow.trust is Trust.TRUSTED
        and workflow.trigger.enabled
    ]
    if not candidates:
        return []
    caps = probes.capabilities()
    return [workflow for workflow in candidates if not check(workflow, caps)]
