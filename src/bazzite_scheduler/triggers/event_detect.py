"""Pure Event edge detection using the readings of each watcher tick."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from bazzite_scheduler.engine.model import NO_ITEMS, ItemList, Kind, Workflow
from bazzite_scheduler.triggers.event_model import (
    DeviceRef,
    DriveRef,
    EventKind,
    EventSpec,
    event_fingerprint,
    event_label,
    parse_event_settings,
)
from bazzite_scheduler.triggers.power import PowerState


@dataclass(frozen=True)
class Readings:
    power: PowerState | None = None
    apps: frozenset[str] | None = None
    game_id: str | None = None
    game_name: str | None = None
    route_up: bool | None = None
    wifi_name: str | None = None
    idle_ms: int | None = None
    inhibited: bool = False
    drives: Mapping[Path, DriveRef] | None = None
    bt_connected: Mapping[str, str] | None = None
    slept: bool = False
    session_start: Literal["desktop", "gaming"] | None = None


@dataclass(frozen=True)
class Occurrence:
    workflow_id: str
    event_index: int
    label: str
    variables: Mapping[str, str]
    items: ItemList
    fingerprint: str


type ArmState = Mapping[str, bool]
type _Rule = Callable[
    [EventSpec, PowerState, PowerState | None, bool | None], tuple[bool, bool]
]


def _level_edge(
    event: EventSpec,
    current: PowerState,
    previous: PowerState | None,
    armed: bool | None,
) -> tuple[bool, bool]:
    if current.level is None or event.percent is None:
        return False, False
    safe_side = (
        current.level > event.percent
        if event.kind is EventKind.BATTERY_BELOW
        else current.level < event.percent
    )
    return bool(previous and armed and not safe_side), safe_side


def _charger_edge(
    event: EventSpec,
    current: PowerState,
    previous: PowerState | None,
    armed: bool | None,
) -> tuple[bool, bool]:
    connected = event.kind is EventKind.CHARGER_CONNECTED
    changed = (
        previous is not None
        and previous.has_battery
        and previous.on_ac != current.on_ac
        and current.on_ac == connected
    )
    return armed is not None and changed, True


_POWER_RULES: dict[EventKind, _Rule] = {
    EventKind.BATTERY_BELOW: _level_edge,
    EventKind.BATTERY_ABOVE: _level_edge,
    EventKind.CHARGER_CONNECTED: _charger_edge,
    EventKind.CHARGER_DISCONNECTED: _charger_edge,
}


@dataclass(frozen=True)
class _Match:
    label: str
    variables: Mapping[str, str]
    items: ItemList = NO_ITEMS


def _app_change(event: EventSpec, prev: Readings, cur: Readings) -> _Match | None:
    if prev.apps is None or cur.apps is None or event.app_id is None:
        return None
    opened = event.kind is EventKind.APP_OPENED
    changed = cur.apps - prev.apps if opened else prev.apps - cur.apps
    if event.app_id not in changed:
        return None
    name = event.app_name or event.app_id
    items = ItemList.of(Kind.TEXT, [name]) if opened else NO_ITEMS
    return _Match(event_label(event), {"event_app_name": name}, items)


def _game_change(event: EventSpec, prev: Readings, cur: Readings) -> _Match | None:
    if prev.game_id is None or cur.game_id is None or prev.game_id == cur.game_id:
        return None
    started = event.kind is EventKind.GAME_STARTED
    source = cur if started else prev
    app_id = source.game_id
    if not app_id or event.game_id not in (None, app_id):
        return None
    name = event.game_name or source.game_name or "Non-Steam game"
    items = ItemList.of(Kind.TEXT, [name]) if started else NO_ITEMS
    label = event_label(replace(event, game_name=name))
    return _Match(label, {"event_game_name": name, "event_game_id": app_id}, items)


def _route_change(event: EventSpec, prev: Readings, cur: Readings) -> _Match | None:
    connected = event.kind is EventKind.NETWORK_CONNECTED
    if (
        prev.route_up is None
        or prev.route_up == cur.route_up
        or cur.route_up is not connected
    ):
        return None
    variables = {"event_network_name": cur.wifi_name or ""} if connected else {}
    return _Match(event_label(event), variables)


def _wifi_change(event: EventSpec, prev: Readings, cur: Readings) -> _Match | None:
    if (
        prev.wifi_name is None
        or cur.wifi_name is None
        or prev.wifi_name == cur.wifi_name
    ):
        return None
    name = cur.wifi_name if event.kind is EventKind.WIFI_JOINED else prev.wifi_name
    if not name or event.network not in (None, name):
        return None
    return _Match(
        event_label(replace(event, network=name)), {"event_network_name": name}
    )


def _storage_change(event: EventSpec, prev: Readings, cur: Readings) -> _Match | None:
    if prev.drives is None or cur.drives is None:
        return None
    connected = event.kind is EventKind.STORAGE_CONNECTED
    source, other = (
        (cur.drives, prev.drives) if connected else (prev.drives, cur.drives)
    )
    for mount in sorted(source):
        drive = source[mount]
        if mount in other and drive.uuid == other[mount].uuid:
            continue
        if event.drive is not None and event.drive.uuid != drive.uuid:
            continue
        name = drive.label or mount.name
        label = event_label(replace(event, drive=DriveRef(drive.uuid, name)))
        items = ItemList.of(Kind.FILE, [str(mount)]) if connected else NO_ITEMS
        return _Match(label, {"event_drive_name": name}, items)
    return None


def _bluetooth_change(event: EventSpec, prev: Readings, cur: Readings) -> _Match | None:
    if prev.bt_connected is None or cur.bt_connected is None:
        return None
    connected = event.kind is EventKind.BLUETOOTH_CONNECTED
    source, other = (
        (cur.bt_connected, prev.bt_connected)
        if connected
        else (prev.bt_connected, cur.bt_connected)
    )
    for address in sorted(source.keys() - other.keys()):
        if event.device is not None and event.device.address != address:
            continue
        name = source[address]
        label = event_label(replace(event, device=DeviceRef(address, name)))
        return _Match(label, {"event_device_name": name})
    return None


_CHANGE_RULES: dict[
    EventKind,
    tuple[str, Callable[[EventSpec, Readings, Readings], _Match | None]],
] = {
    EventKind.APP_OPENED: ("apps", _app_change),
    EventKind.APP_CLOSED: ("apps", _app_change),
    EventKind.GAME_STARTED: ("game", _game_change),
    EventKind.GAME_CLOSED: ("game", _game_change),
    EventKind.NETWORK_CONNECTED: ("network", _route_change),
    EventKind.NETWORK_DISCONNECTED: ("network", _route_change),
    EventKind.WIFI_JOINED: ("wifi", _wifi_change),
    EventKind.WIFI_LEFT: ("wifi", _wifi_change),
    EventKind.STORAGE_CONNECTED: ("drives", _storage_change),
    EventKind.STORAGE_REMOVED: ("drives", _storage_change),
    EventKind.BLUETOOTH_CONNECTED: ("bluetooth", _bluetooth_change),
    EventKind.BLUETOOTH_DISCONNECTED: ("bluetooth", _bluetooth_change),
}


_SESSION_KINDS = {EventKind.WAKE, EventKind.SESSION_STARTED}
_IDLE_KINDS = {EventKind.IDLE, EventKind.BACK_FROM_IDLE}


def idle_events(watched: Sequence[Workflow]) -> tuple[EventSpec, ...]:
    return tuple(
        event
        for workflow in watched
        for event in parse_event_settings(workflow.trigger.extra["event"]).events
        if event.kind in _IDLE_KINDS
    )


def idle_threshold_ms(event: EventSpec) -> int:
    return (event.minutes or (15 if event.kind is EventKind.IDLE else 5)) * 60_000


def _idle_edge(
    event: EventSpec, prev: Readings | None, cur: Readings, armed: bool | None
) -> tuple[_Match | None, bool]:
    if cur.idle_ms is None:
        return None, False
    threshold = idle_threshold_ms(event)
    qualifies = cur.idle_ms >= threshold and (
        event.ignore_inhibitors or not cur.inhibited
    )
    have_baseline = prev is not None and prev.idle_ms is not None and armed is True
    if event.kind is EventKind.IDLE:
        fired, ready = have_baseline and qualifies, not qualifies
    else:
        fired, ready = have_baseline and cur.idle_ms < threshold, qualifies
    return (_Match(event_label(event), {}) if fired else None), ready


def needed_probes(watched: Sequence[Workflow]) -> frozenset[str]:
    needed = set()
    for workflow in watched:
        for event in parse_event_settings(workflow.trigger.extra["event"]).events:
            if event.kind in _POWER_RULES:
                needed.add("power")
            elif event.kind is EventKind.WAKE:
                needed.add("wake")
            elif event.kind is EventKind.SESSION_STARTED:
                needed.add("session")
            elif event.kind in _IDLE_KINDS:
                needed.add("idle")
            elif change := _CHANGE_RULES.get(event.kind):
                needed.add(change[0])
    return frozenset(needed)


def _observe(
    event: EventSpec, prev: Readings | None, cur: Readings, armed: bool | None
) -> tuple[_Match | None, bool]:
    if event.kind is EventKind.WAKE:
        return (
            _Match(event_label(event), {}) if cur.slept and armed is not None else None
        ), True
    if event.kind is EventKind.SESSION_STARTED:
        fired = cur.session_start is not None and event.session == cur.session_start
        return (_Match(event_label(event), {}) if fired else None), True
    if event.kind in _IDLE_KINDS:
        return _idle_edge(event, prev, cur, armed)
    if rule := _POWER_RULES.get(event.kind):
        power = cur.power
        if power is None or not power.has_battery:
            return None, False
        fired, ready = rule(
            event, power, prev.power if prev is not None else None, armed
        )
        if not fired:
            return None, ready
        level = str(power.level) if power.level is not None else ""
        return _Match(event_label(event), {"event_battery_level": level}), ready
    if (
        (change := _CHANGE_RULES.get(event.kind))
        and prev is not None
        and armed is not None
    ):
        return change[1](event, prev, cur), True
    return None, True


def step(
    prev: Readings | None, cur: Readings, watched: Sequence[Workflow], armed: ArmState
) -> tuple[list[Occurrence], ArmState]:
    """Update arm flags and keep only the first matching event per workflow."""
    occurrences: list[Occurrence] = []
    next_armed: dict[str, bool] = {}
    for workflow in watched:
        chosen = False
        for index, event in enumerate(
            parse_event_settings(workflow.trigger.extra["event"]).events
        ):
            if (
                event.kind not in _POWER_RULES
                and event.kind not in _CHANGE_RULES
                and event.kind not in _IDLE_KINDS
                and event.kind not in _SESSION_KINDS
            ):
                continue
            fingerprint = event_fingerprint(event)
            key = f"{workflow.id}/{index}/{fingerprint}"
            match, next_armed[key] = _observe(event, prev, cur, armed.get(key))
            if match is not None and not chosen:
                occurrences.append(
                    Occurrence(
                        workflow.id,
                        index,
                        match.label,
                        match.variables,
                        match.items,
                        fingerprint,
                    )
                )
                chosen = True
    return occurrences, next_armed
