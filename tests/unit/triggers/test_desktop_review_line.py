from pathlib import Path

import pytest

from bazzite_scheduler import triggers
from bazzite_scheduler.engine.model import TriggerSettings, Trust, WorkflowType
from bazzite_scheduler.engine.review import review_summary
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import desktop_sync, unit_sync
from bazzite_scheduler.triggers.desktop_entries import EntryFolders
from tests.integration.support import FIXTURES
from tests.unit.builders import make_workflow
from tests.unit.fake_actions import make_registry


@pytest.mark.parametrize(
    ("managers", "description"),
    [
        ("dolphin_and_files", "Dolphin and Files menus"),
        ("dolphin", "Dolphin menu"),
        ("files", "Files menu"),
    ],
)
def test_review_discloses_the_quick_action_destination(
    managers: str, description: str
) -> None:
    workflow = make_workflow(
        type=WorkflowType.QUICK_ACTION,
        name="Resize Photos",
        trigger=TriggerSettings(
            desktop={
                "kind": "images",
                "file_managers": managers,
                "icon": "",
                "show_progress_window": False,
            }
        ),
    )
    summary = review_summary(workflow, make_registry(), triggers.TYPE_RULES)
    assert (
        summary.trigger_line
        == f"Adds “Resize Photos” to the {description} for image files."
    )


def test_application_review_discloses_the_launcher() -> None:
    workflow = make_workflow(type=WorkflowType.APPLICATION, name="Open workflow")
    summary = review_summary(workflow, make_registry(), triggers.TYPE_RULES)
    assert summary.trigger_line == "Adds “Open workflow” to the app launcher."


def test_desktop_entries_follow_import_review_and_trust_revocation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = WorkflowStore(tmp_path / "workflows")
    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    monkeypatch.setattr(EntryFolders, "defaults", lambda: folders)
    monkeypatch.setattr(desktop_sync, "data_home", lambda: tmp_path / "data")
    monkeypatch.setattr(
        unit_sync, "sync", lambda *args, **kwargs: triggers.SyncReport()
    )
    imported = store.import_bytes(
        (FIXTURES / "v1/quick-action-images.json").read_bytes()
    )
    assert imported.trust is Trust.UNTRUSTED
    assert not triggers.sync_all([imported])
    assert not folders.dolphin.exists() and not folders.files.exists()

    store.set_trust(imported.id)
    assert not triggers.sync_all([store.load(imported.id)])
    assert (folders.dolphin / f"bazzite-scheduler-{imported.id}.desktop").exists()
    assert (folders.files / imported.name).exists()

    store.update_fields(imported.id, trust=Trust.UNTRUSTED)
    assert not triggers.sync_all([store.load(imported.id)])
    assert list(folders.dolphin.iterdir()) == []
    assert list(folders.files.iterdir()) == []
