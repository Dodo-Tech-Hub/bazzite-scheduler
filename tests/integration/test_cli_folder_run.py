"""A Folder change passes a settled batch through the real CLI."""

import json
from pathlib import Path

from bazzite_scheduler.storage.folder_state import FolderStateStore
from tests.integration.support import FIXTURES, install_data, run_cli


def test_folder_change_baselines_then_records_only_the_new_batch() -> None:
    folder = Path.home() / "incoming"
    folder.mkdir()
    (folder / "before.txt").touch()
    raw = json.loads((FIXTURES / "v1/folder_action.json").read_text())
    raw["trigger"]["folder"].update(path=str(folder), settle_seconds=1)
    workflow_id = install_data(raw)

    first = run_cli("run", workflow_id, "--trigger", "Folder change")
    assert first.returncode == 0
    assert "remembered the current contents" in first.stderr

    state = FolderStateStore()
    baseline = state.load(workflow_id)
    assert baseline is not None and baseline.names == frozenset({"before.txt"})
    (folder / "new.txt").touch()
    assert run_cli("run", workflow_id).returncode == 0
    assert state.load(workflow_id) == baseline

    second = run_cli("run", workflow_id, "--trigger", "Folder change", "--json")
    assert second.returncode == 0
    record = json.loads(second.stdout)
    assert record["trigger"] == "Folder change"
    assert record["input"] == {"kind": "file", "values": [str(folder / "new.txt")]}
    remembered = state.load(workflow_id)
    assert remembered is not None and remembered.names == frozenset(
        {"before.txt", "new.txt"}
    )
