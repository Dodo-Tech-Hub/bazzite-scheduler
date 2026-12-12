"""The shared watcher follows the set of trusted enabled Event workflows."""

from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Trust, Workflow
from bazzite_scheduler.storage.event_state import EventRunState, EventStateStore
from bazzite_scheduler.storage.owned_files import WATCHER_UNIT
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import probes, systemd, unit_sync, units
from tests.unit.builders import at
from tests.unit.triggers.test_unit_sync import Host

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")


@pytest.fixture
def event_workflow(monkeypatch: pytest.MonkeyPatch) -> Workflow:
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(True, False, False, False, "none", "desktop"),
    )
    return WorkflowStore().load_path(FIXTURE)


def test_watcher_sync_is_idempotent_and_global_even_for_one_workflow(
    event_workflow: Workflow, unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = Host(monkeypatch)
    path = unit_dir / WATCHER_UNIT
    other = "00700000-0000-4000-8000-000000000099"

    assert not unit_sync.sync([event_workflow], only=other).problems
    assert path.read_text() == units.render_watcher()
    assert host.writes() == [("daemon_reload",), ("enable", WATCHER_UNIT, True)]
    assert host.calls.count(("is_enabled",)) == 1

    host.calls.clear()
    assert not unit_sync.sync([event_workflow], only=other).changes
    assert not host.writes()
    assert host.calls.count(("is_enabled",)) == 1

    paused = replace(
        event_workflow, trigger=replace(event_workflow.trigger, enabled=False)
    )
    assert not unit_sync.sync([paused], only=event_workflow.id).problems
    assert not path.exists()
    assert ("disable", WATCHER_UNIT, True) in host.writes()


def test_changes_restart_the_running_watcher(
    event_workflow: Workflow, unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = Host(monkeypatch)
    host.enabled[WATCHER_UNIT] = "enabled"
    monkeypatch.setattr(
        systemd, "try_restart", host._record("try_restart"), raising=False
    )
    path = unit_dir / WATCHER_UNIT
    path.write_text(units.render_watcher().replace("RestartSec=4", "RestartSec=30"))

    assert not unit_sync.sync([event_workflow]).problems
    assert host.writes() == [("daemon_reload",), ("try_restart", WATCHER_UNIT)]
    assert path.read_text() == units.render_watcher()


def test_untrusted_or_unavailable_events_do_not_get_a_watcher(
    event_workflow: Workflow, unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = Host(monkeypatch)
    assert not unit_sync.sync([replace(event_workflow, trust=Trust.UNTRUSTED)]).changes
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(False, False, False, False, "none", "desktop"),
    )
    assert not unit_sync.sync([event_workflow]).changes
    assert not (unit_dir / WATCHER_UNIT).exists()
    assert not host.calls


def test_watcher_conflicting_file_is_preserved(
    event_workflow: Workflow, unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = Host(monkeypatch)
    path = unit_dir / WATCHER_UNIT
    path.write_text("user file")

    assert unit_sync.sync([event_workflow]).problems
    assert path.read_text() == "user file"
    assert not host.calls


def test_remove_all_pauses_event_and_deletion_removes_cooldown(
    event_workflow: Workflow, unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    Host(monkeypatch)
    store = WorkflowStore()
    store.save(event_workflow)
    assert not unit_sync.sync([event_workflow]).problems

    assert not unit_sync.remove_all(store).problems
    assert not (unit_dir / WATCHER_UNIT).exists()
    assert store.load(event_workflow.id).trigger.enabled is False

    state = EventStateStore()
    state.write_run(event_workflow.id, EventRunState(at(0)))
    store.delete(event_workflow.id)
    assert state.read_run(event_workflow.id) == EventRunState()
