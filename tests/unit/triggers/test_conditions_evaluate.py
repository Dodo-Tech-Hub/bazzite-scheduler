"""All condition kinds evaluate independently and report failures in order."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, time
from typing import Any

import pytest

from bazzite_scheduler.triggers.conditions import evaluate
from bazzite_scheduler.triggers.event_model import ConditionKind, ConditionSpec
from bazzite_scheduler.triggers.power import PowerState
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.triggers.schedule import Weekday

NOW = datetime(2026, 12, 11, 23, 30, tzinfo=UTC)
CAPS = Capabilities(True, True, True, True, "gnome", "desktop")
POWER = PowerState(True, True, 40)
WIFI = "Home"
APP = "org.gnome.Calculator"
GAME = "4242"


@dataclass(frozen=True)
class Readings:
    now: datetime = NOW
    caps: Capabilities = CAPS
    power: PowerState | None = POWER
    route_up: bool | None = True
    wifi_name: str | None = WIFI
    metered: bool | None = False
    idle_ms: int | None = 180_000
    apps: frozenset[str] | None = frozenset({APP})
    game_id: str | None = GAME


@pytest.mark.parametrize(
    ("kind", "fields", "changes"),
    [
        ("plugged_in", {}, {"power": PowerState(True, False, 40)}),
        ("on_battery", {}, {"power": PowerState(True, False, 40)}),
        ("battery_at_least", {"percent": 40}, {"power": PowerState(True, True, 39)}),
        ("battery_below", {"percent": 45}, {"power": PowerState(True, True, 45)}),
        (
            "time_between",
            {"start": time(22), "end": time(7)},
            {"now": NOW.replace(hour=7, minute=0)},
        ),
        ("weekdays", {"days": (Weekday.FRI,)}, {"now": NOW.replace(day=12, hour=1)}),
        ("network_connected", {}, {"route_up": False}),
        ("on_wifi", {"network": WIFI}, {"wifi_name": "Office"}),
        ("not_metered", {}, {"metered": True}),
        ("user_idle", {"minutes": 3}, {"idle_ms": 179_999}),
        ("user_active", {}, {"idle_ms": 59_999}),
        (
            "app_running",
            {"app_id": APP, "app_name": "Calculator"},
            {"apps": frozenset()},
        ),
        (
            "app_not_running",
            {"app_id": APP, "app_name": "Calculator"},
            {"apps": frozenset()},
        ),
        ("game_running", {"game_id": GAME, "game_name": "Game"}, {"game_id": ""}),
        ("no_game_running", {}, {"game_id": ""}),
        ("desktop_mode", {}, {"caps": replace(CAPS, session="gaming")}),
        ("gaming_mode", {}, {"caps": replace(CAPS, session="gaming")}),
    ],
)
def test_each_kind_has_a_passing_and_failing_case(
    kind: str, fields: dict[str, Any], changes: dict[str, Any]
) -> None:
    condition = ConditionSpec(ConditionKind(kind), **fields)
    first = evaluate([condition], Readings())
    second = evaluate([condition], replace(Readings(), **changes))
    assert sorted((len(first), len(second))) == [0, 1]


def test_evaluate_reports_failures_in_workflow_order() -> None:
    conditions = [
        ConditionSpec(ConditionKind.ON_BATTERY),
        ConditionSpec(ConditionKind.BATTERY_AT_LEAST, percent=60),
        ConditionSpec(ConditionKind.PLUGGED_IN),
        ConditionSpec(ConditionKind.NO_GAME_RUNNING),
    ]
    assert evaluate(conditions, Readings()) == [
        "On battery",
        "Battery at least 60%",
        "No game is running",
    ]


def test_unavailable_readings_fail_even_for_negative_conditions() -> None:
    readings = replace(Readings(), power=None, apps=None, game_id=None, metered=None)
    conditions = [
        ConditionSpec(ConditionKind.BATTERY_BELOW, percent=45),
        ConditionSpec(ConditionKind.APP_NOT_RUNNING, app_id=APP, app_name="Calculator"),
        ConditionSpec(ConditionKind.NO_GAME_RUNNING),
        ConditionSpec(ConditionKind.NOT_METERED),
    ]
    assert evaluate(conditions, readings) == [
        message + " (cannot be checked on this computer)"
        for message in (
            "Battery below 45%",
            "Calculator is not running",
            "No game is running",
            "Not on a metered connection",
        )
    ]


def test_probe_reads_only_needed_facts_and_caches_host_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bazzite_scheduler.host.bridge import HostUnreachable
    from bazzite_scheduler.triggers import probes
    from bazzite_scheduler.triggers.conditions import Probe

    calls: list[str] = []

    def running_apps() -> frozenset[str]:
        calls.append("apps")
        raise HostUnreachable()

    def unexpected_route() -> str | None:
        raise AssertionError("No condition needs the route")

    monkeypatch.setattr(probes, "running_apps", running_apps)
    monkeypatch.setattr(probes, "default_route_interface", unexpected_route)
    condition = ConditionSpec(
        ConditionKind.APP_RUNNING, app_id=APP, app_name="Calculator"
    )

    assert len(evaluate([condition, condition], Probe(NOW, CAPS))) == 2
    assert calls == ["apps"]
