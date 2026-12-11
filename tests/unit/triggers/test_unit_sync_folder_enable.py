"""Folder unit activation must start from a fresh on-disk baseline."""

from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.storage.folder_state import FolderStateStore
from bazzite_scheduler.triggers import systemd, unit_sync
from bazzite_scheduler.triggers.units import folder_unit_names
from tests.unit.triggers.test_folder_units_render import workflow
from tests.unit.triggers.test_unit_sync import Host


def test_enable_folder_baselines_before_systemd_activation(
    unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path.home() / "incoming"
    folder.mkdir()
    (folder / "old").touch()
    configured = workflow(str(folder))
    service, path = folder_unit_names(configured.id)
    host = Host(monkeypatch)
    state = FolderStateStore()

    def enable(name: str, now: bool) -> None:
        saved = state.load(configured.id)
        assert saved is not None and saved.names == frozenset({"old"})
        host.enable(name, now)

    monkeypatch.setattr(systemd, "enable", enable)
    assert not unit_sync.sync([configured]).problems
    assert host.writes() == [
        ("daemon_reload",),
        ("enable", path, True),
        ("enable", service, False),
    ]
    for name in (service, path):
        assert (unit_dir / name).stat().st_mode & 0o777 == 0o600
        assert (
            (unit_dir / name).read_text().startswith("# Managed by Bazzite Scheduler")
        )

    host.calls.clear()
    assert not unit_sync.sync([configured]).changes
    assert not host.writes()


def test_pause_keeps_baseline_and_resume_replaces_it(
    unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path.home() / "incoming"
    folder.mkdir()
    configured = workflow(str(folder))
    service, path = folder_unit_names(configured.id)
    host = Host(monkeypatch)
    state = FolderStateStore()

    assert not unit_sync.sync([configured]).problems
    baseline = state.load(configured.id)
    paused = replace(configured, trigger=replace(configured.trigger, enabled=False))
    host.calls.clear()
    assert not unit_sync.sync([paused]).problems
    assert host.writes() == [("disable", path, True), ("disable", service, False)]
    assert state.load(configured.id) == baseline

    (folder / "while-paused").touch()
    assert not unit_sync.sync([configured]).problems
    resumed = state.load(configured.id)
    assert resumed is not None and resumed.names == frozenset({"while-paused"})

    assert not unit_sync.sync([], only=configured.id).problems
    assert not (unit_dir / path).exists()
    assert not (unit_dir / service).exists()
    assert state.load(configured.id) is None


def test_changing_folder_restarts_the_watch_after_replacing_the_baseline(
    unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = Path.home() / "old"
    new = Path.home() / "new"
    old.mkdir()
    new.mkdir()
    (new / "existing").touch()
    configured = workflow(str(old))
    moved = workflow(str(new))
    host = Host(monkeypatch)
    state = FolderStateStore()
    _, path = folder_unit_names(configured.id)
    assert not unit_sync.sync([configured]).problems
    host.calls.clear()

    def restart(name: str) -> None:
        assert name == path
        saved = state.load(configured.id)
        assert saved is not None and saved.folder == new
        assert saved.names == frozenset({"existing"})
        host.calls.append(("try_restart", name))

    monkeypatch.setattr(systemd, "try_restart", restart)
    assert not unit_sync.sync([moved], only=moved.id).problems
    assert host.writes() == [("daemon_reload",), ("try_restart", path)]
    assert f"PathChanged={new}" in (unit_dir / path).read_text()
