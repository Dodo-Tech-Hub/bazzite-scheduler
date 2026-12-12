"""Folder baselines persist privately and preserve filesystem names."""

import json
from datetime import UTC, datetime
from pathlib import Path

from bazzite_scheduler.engine.model import TriggerSettings
from bazzite_scheduler.storage.folder_state import FolderState, FolderStateStore
from tests.unit.builders import make_workflow


def test_state_round_trip_and_invalid_state(tmp_path: Path) -> None:
    workflow_id = make_workflow([]).id
    store = FolderStateStore(tmp_path)
    state = FolderState(
        tmp_path,
        False,
        tmp_path,
        frozenset({"b", "a", "file\udcff"}),
        (datetime(2026, 12, 10, tzinfo=UTC),),
    )
    assert store.load(workflow_id) is None

    store.save(workflow_id, state)
    path = tmp_path / "folders" / f"{workflow_id}.json"
    assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text())["names"] == ["a", "b", "file\udcff"]
    assert store.load(workflow_id) == state

    path.write_text("invalid JSON", encoding="utf-8")
    assert store.load(workflow_id) is None
    store.delete(workflow_id)
    assert not path.exists()
    store.delete(workflow_id)


def test_reset_uses_current_contents_or_leaves_baseline_pending(tmp_path: Path) -> None:
    folder = tmp_path / "watch"
    workflow = make_workflow(
        [],
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": str(folder), "include_hidden": False, "settle_seconds": 5},
        ),
    )
    store = FolderStateStore(tmp_path)

    def ismount(path: Path) -> bool:
        return path == tmp_path

    assert store.reset(workflow, ismount=ismount) == FolderState(
        folder, False, None, None
    )
    folder.mkdir()
    for name in ("existing", ".hidden", "copy.part"):
        (folder / name).touch()
    expected = FolderState(folder, False, tmp_path, frozenset({"existing"}))
    assert store.reset(workflow, ismount=ismount) == expected
    assert store.load(workflow.id) == expected
