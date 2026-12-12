"""The watcher reads only requested app and game facts."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.triggers import event_watch, probes, steam

NOW = datetime(2026, 12, 10, tzinfo=UTC)


def test_reloads_steam_registry_only_when_its_mtime_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = Path.home() / ".steam" / "registry.vdf"
    registry.parent.mkdir()
    registry.write_text("registry", encoding="utf-8")
    calls: list[Path] = []

    def app_id(home: Path) -> str:
        calls.append(home)
        return str(len(calls))

    monkeypatch.setattr(steam, "running_app_id", app_id)
    system = event_watch._ReadSystem()

    for _ in range(2):
        assert system.read(frozenset({"game"}), NOW).game_id == "1"
    stamp = registry.stat().st_mtime_ns + 1_000_000
    os.utime(registry, ns=(stamp, stamp))
    assert system.read(frozenset({"game"}), NOW).game_id == "2"
    assert system.read(frozenset(), NOW).game_id is None
    assert calls == [Path.home(), Path.home()]


def test_queries_running_apps_only_when_needed(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def running_apps() -> frozenset[str]:
        calls.append("apps")
        return frozenset({"org.example.App"})

    monkeypatch.setattr(probes, "running_apps", running_apps)
    system = event_watch._ReadSystem()
    assert system.read(frozenset(), NOW).apps is None
    assert system.read(frozenset({"apps"}), NOW).apps == frozenset({"org.example.App"})
    assert system.read(frozenset(), NOW).apps is None
    assert calls == ["apps"]
