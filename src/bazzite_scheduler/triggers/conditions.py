"""Evaluate automatic run conditions against one set of system readings."""

from collections.abc import Callable, Sequence
from datetime import datetime
from functools import cached_property
from pathlib import Path
from typing import Protocol

from bazzite_scheduler.host.bridge import HostError
from bazzite_scheduler.triggers import probes, steam
from bazzite_scheduler.triggers.event_model import (
    ConditionKind,
    ConditionSpec,
    condition_summary,
)
from bazzite_scheduler.triggers.power import PowerState, power_state
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.triggers.schedule import Weekday


class ConditionReadings(Protocol):
    """Facts for one evaluation. None means unavailable; empty names mean no match."""

    @property
    def now(self) -> datetime: ...
    @property
    def caps(self) -> Capabilities: ...
    @property
    def power(self) -> PowerState | None: ...
    @property
    def route_up(self) -> bool | None: ...
    @property
    def wifi_name(self) -> str | None: ...
    @property
    def metered(self) -> bool | None: ...
    @property
    def idle_ms(self) -> int | None: ...
    @property
    def apps(self) -> frozenset[str] | None: ...
    @property
    def game_id(self) -> str | None: ...


class Probe:
    """Cache the readings requested by one condition evaluation."""

    def __init__(self, now: datetime, caps: Capabilities) -> None:
        self.now = now
        self.caps = caps

    @cached_property
    def power(self) -> PowerState:
        return power_state()

    @cached_property
    def _route(self) -> str | None:
        return probes.default_route_interface()

    @property
    def route_up(self) -> bool:
        return self._route is not None

    @cached_property
    def wifi_name(self) -> str | None:
        return _available(lambda: probes.active_wifi_name() or "")

    @cached_property
    def metered(self) -> bool | None:
        if self._route is None:
            return None
        device = self._route
        return _available(lambda: probes.is_metered(device))

    @cached_property
    def idle_ms(self) -> int | None:
        source = self.caps.idle_source
        reading = _available(lambda: probes.idle_ms(source))
        if reading is not None and reading >= 60_000 and probes.idle_inhibited(source):
            return 0
        return reading

    @cached_property
    def apps(self) -> frozenset[str] | None:
        return _available(probes.running_apps)

    @cached_property
    def game_id(self) -> str | None:
        try:
            return steam.running_app_id(Path.home()) or ""
        except OSError, ValueError:
            return None


def _available[T](read: Callable[[], T]) -> T | None:
    try:
        return read()
    except HostError:
        return None


def _matches[T](value: T | None, predicate: Callable[[T], bool]) -> bool | None:
    return None if value is None else predicate(value)


def _battery(probe: ConditionReadings) -> PowerState | None:
    power = probe.power if probe.caps.has_battery else None
    return power if power is not None and power.has_battery else None


def _battery_level(probe: ConditionReadings) -> int | None:
    power = _battery(probe)
    return power.level if power is not None else None


def _time_between(condition: ConditionSpec, probe: ConditionReadings) -> bool | None:
    start, end = condition.start, condition.end
    if start is None or end is None or start == end:
        return None
    current = probe.now.time()
    if start < end:
        return start <= current < end
    return current >= start or current < end


def _on_wifi(condition: ConditionSpec, probe: ConditionReadings) -> bool | None:
    wifi = probe.wifi_name if probe.caps.has_wifi else None
    return _matches(wifi, lambda name: bool(name) and condition.network in (None, name))


def _idle(probe: ConditionReadings) -> int | None:
    return probe.idle_ms if probe.caps.idle_source != "none" else None


def _game(probe: ConditionReadings) -> str | None:
    return probe.game_id if probe.caps.has_steam else None


_EVALUATORS: dict[
    ConditionKind, Callable[[ConditionSpec, ConditionReadings], bool | None]
] = {
    ConditionKind.PLUGGED_IN: lambda _, p: _matches(_battery(p), lambda b: b.on_ac),
    ConditionKind.ON_BATTERY: lambda _, p: _matches(_battery(p), lambda b: not b.on_ac),
    ConditionKind.BATTERY_AT_LEAST: lambda c, p: _matches(
        _battery_level(p), lambda level: c.percent is not None and level >= c.percent
    ),
    ConditionKind.BATTERY_BELOW: lambda c, p: _matches(
        _battery_level(p), lambda level: c.percent is not None and level < c.percent
    ),
    ConditionKind.TIME_BETWEEN: _time_between,
    ConditionKind.WEEKDAYS: lambda c, p: tuple(Weekday)[p.now.weekday()] in c.days,
    ConditionKind.NETWORK_CONNECTED: lambda _, p: p.route_up,
    ConditionKind.ON_WIFI: _on_wifi,
    ConditionKind.NOT_METERED: lambda _, p: _matches(
        p.metered, lambda metered: not metered
    ),
    ConditionKind.USER_IDLE: lambda c, p: _matches(
        _idle(p), lambda ms: c.minutes is not None and ms >= c.minutes * 60_000
    ),
    ConditionKind.USER_ACTIVE: lambda _, p: _matches(_idle(p), lambda ms: ms < 60_000),
    ConditionKind.APP_RUNNING: lambda c, p: _matches(
        p.apps, lambda apps: c.app_id is not None and c.app_id in apps
    ),
    ConditionKind.APP_NOT_RUNNING: lambda c, p: _matches(
        p.apps, lambda apps: c.app_id is not None and c.app_id not in apps
    ),
    ConditionKind.GAME_RUNNING: lambda c, p: _matches(
        _game(p), lambda game: bool(game) and c.game_id in (None, game)
    ),
    ConditionKind.NO_GAME_RUNNING: lambda _, p: _matches(
        _game(p), lambda game: not game
    ),
    ConditionKind.DESKTOP_MODE: lambda _, p: p.caps.session == "desktop",
    ConditionKind.GAMING_MODE: lambda _, p: p.caps.session == "gaming",
}


def evaluate(
    conditions: Sequence[ConditionSpec], probe: ConditionReadings
) -> list[str]:
    """Return failed condition summaries in workflow order."""
    failures = []
    for condition in conditions:
        try:
            result = _EVALUATORS[condition.kind](condition, probe)
        except HostError:
            result = None
        if result is not True:
            summary = condition_summary(condition, clock_24h=True)
            if result is None:
                summary += " (cannot be checked on this computer)"
            failures.append(summary)
    return failures
