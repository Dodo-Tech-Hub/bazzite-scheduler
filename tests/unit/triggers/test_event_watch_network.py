"""Wi-Fi probing uses route and interface state instead of querying every tick."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from bazzite_scheduler.triggers import event_watch, probes

NOW = datetime(2026, 12, 10, tzinfo=UTC)


def test_wifi_reader_updates_on_route_state_and_periodic_refresh(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wlan = tmp_path / "wlan0"
    (wlan / "wireless").mkdir(parents=True)
    operstate = wlan / "operstate"
    operstate.write_text("up\n", encoding="ascii")
    choices = iter(("Home", "Office", None, "Cafe"))
    routes = ["wlan0"]
    monkeypatch.setattr(probes, "default_route_interface", lambda: routes[-1])
    monkeypatch.setattr(probes, "active_wifi_name", lambda: next(choices))
    system = event_watch._ReadSystem(tmp_path)
    needs = frozenset({"wifi"})

    assert system.read(needs, NOW).wifi_name == "Home"
    assert system.read(needs, NOW + timedelta(seconds=55)).wifi_name == "Home"
    assert system.read(needs, NOW + timedelta(seconds=60)).wifi_name == "Office"
    operstate.write_text("down\n", encoding="ascii")
    assert system.read(needs, NOW + timedelta(seconds=65)).wifi_name == ""
    routes.append("eth0")
    assert system.read(needs, NOW + timedelta(seconds=70)).wifi_name == "Cafe"
