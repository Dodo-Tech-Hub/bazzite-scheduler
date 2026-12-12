"""Idle polling waits for thresholds and reacts quickly to resumed input."""

from datetime import UTC, datetime, timedelta

import pytest

from bazzite_scheduler.triggers import event_watch, probes
from bazzite_scheduler.triggers.event_model import EventKind, EventSpec

NOW = datetime(2026, 12, 11, tzinfo=UTC)


def test_adaptive_polling_and_inhibitor_queries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(probes, "idle_source", lambda: "gnome")
    levels = iter((0, 57_000, 62_000, 200))
    calls: list[str] = []

    def read(source: str) -> int:
        calls.append("idle")
        return next(levels)

    def inhibit(source: str) -> bool:
        calls.append("inhibit")
        return False

    monkeypatch.setattr(probes, "idle_ms", read)
    monkeypatch.setattr(probes, "idle_inhibited", inhibit)
    system = event_watch._ReadSystem()
    needed = frozenset({"idle"})
    watched = (EventSpec(EventKind.BACK_FROM_IDLE, minutes=1),)

    def tick(seconds: int) -> int | None:
        return system.read(needed, NOW + timedelta(seconds=seconds), watched).idle_ms

    assert system.read(frozenset(), NOW).idle_ms is None
    assert calls == []
    assert tick(0) == tick(55) == 0
    assert tick(60) == tick(64) == 57_000
    assert tick(65) == tick(69) == 62_000
    assert tick(70) == 200
    assert calls == ["idle", "idle", "idle", "inhibit", "idle"]


def test_idle_polling_caps_the_wait_at_one_minute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(probes, "idle_source", lambda: "gnome")
    levels = iter((0, 60_000))
    monkeypatch.setattr(probes, "idle_ms", lambda _: next(levels))
    system = event_watch._ReadSystem()
    watched = (EventSpec(EventKind.IDLE, minutes=15),)
    needs = frozenset({"idle"})

    assert system.read(needs, NOW, watched).idle_ms == 0
    assert system.read(needs, NOW + timedelta(seconds=59), watched).idle_ms == 0
    assert system.read(needs, NOW + timedelta(seconds=60), watched).idle_ms == 60_000
