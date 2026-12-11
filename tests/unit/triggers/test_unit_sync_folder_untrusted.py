"""Imported watches need both a review and explicit activation."""

from pathlib import Path

import pytest

from bazzite_scheduler import triggers
from bazzite_scheduler.engine.model import Trust
from bazzite_scheduler.engine.review import review_summary
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import unit_sync
from tests.integration.support import FIXTURES
from tests.unit.fake_actions import make_registry
from tests.unit.triggers.test_unit_sync import Host


def test_import_and_review_keep_folder_watch_off(
    tmp_path: Path, unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "incoming"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    fixture = (FIXTURES / "v1" / "folder_action.json").read_text()
    fixture = fixture.replace("/var/mnt/data/incoming", str(folder))
    host = Host(monkeypatch)

    def unexpected_sync(*args: object, **kwargs: object) -> None:
        pytest.fail("Import must not sync triggers")

    monkeypatch.setattr(triggers, "sync_all", unexpected_sync)
    store = WorkflowStore(tmp_path / "workflows")
    imported = store.import_bytes(fixture.encode())
    assert imported.trust is Trust.UNTRUSTED
    assert imported.trigger.enabled is False
    assert host.calls == []

    # Repair must also refuse an untrusted workflow with its switch set.
    store.update_fields(imported.id, enabled=True)
    enabled_import = store.load(imported.id)
    assert not unit_sync.sync([enabled_import]).problems
    assert list(unit_dir.iterdir()) == []
    rows, _ = unit_sync.status([enabled_import])
    assert rows[0].state is unit_sync.ScheduleState.NEEDS_REVIEW

    store.update_fields(imported.id, enabled=False)
    summary = review_summary(
        store.load(imported.id), make_registry(), triggers.TYPE_RULES
    )
    assert summary.trigger_line == f"Runs when files are added to {folder}"
    store.set_trust(imported.id)
    reviewed = store.load(imported.id)
    assert reviewed.trust is Trust.TRUSTED
    assert reviewed.trigger.enabled is False
    assert not unit_sync.sync([reviewed]).problems
    assert list(unit_dir.iterdir()) == []
    rows, _ = unit_sync.status([reviewed])
    assert rows[0].state is unit_sync.ScheduleState.PAUSED
