"""Pure Event edge detection using the readings of each watcher tick."""

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass

from bazzite_scheduler.engine.model import NO_ITEMS, ItemList, Workflow
from bazzite_scheduler.triggers.event_model import (
    EventKind,
    EventSpec,
    event_label,
    parse_event_settings,
)
from bazzite_scheduler.triggers.power import PowerState


@dataclass(frozen=True)
class Readings:
    power: PowerState | None = None


@dataclass(frozen=True)
class Occurrence:
    workflow_id: str
    event_index: int
    label: str
    variables: Mapping[str, str]
    items: ItemList = NO_ITEMS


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


def needed_probes(watched: Sequence[Workflow]) -> frozenset[str]:
    needs_power = any(
        event.kind in _POWER_RULES
        for workflow in watched
        for event in parse_event_settings(workflow.trigger.extra["event"]).events
    )
    return frozenset({"power"}) if needs_power else frozenset()


def _arm_key(workflow_id: str, index: int, event: EventSpec) -> str:
    settings = json.dumps(asdict(event), sort_keys=True).encode("utf-8")
    return f"{workflow_id}/{index}/{hashlib.sha256(settings).hexdigest()}"


def step(
    prev: Readings | None, cur: Readings, watched: Sequence[Workflow], armed: ArmState
) -> tuple[list[Occurrence], ArmState]:
    """Update arm flags and keep only the first matching event per workflow."""
    occurrences: list[Occurrence] = []
    next_armed: dict[str, bool] = {}
    power = cur.power
    if power is None or not power.has_battery:
        return occurrences, next_armed
    previous = prev.power if prev is not None else None
    for workflow in watched:
        chosen = False
        for index, event in enumerate(
            parse_event_settings(workflow.trigger.extra["event"]).events
        ):
            rule = _POWER_RULES.get(event.kind)
            if rule is None:
                continue
            key = _arm_key(workflow.id, index, event)
            fired, next_armed[key] = rule(event, power, previous, armed.get(key))
            if fired and not chosen:
                level = str(power.level) if power.level is not None else ""
                occurrences.append(
                    Occurrence(
                        workflow.id,
                        index,
                        event_label(event),
                        {"event_battery_level": level},
                    )
                )
                chosen = True
    return occurrences, next_armed
