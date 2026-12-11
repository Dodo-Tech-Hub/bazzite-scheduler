"""Check the Folder Action baseline budget on a 50,000-entry folder."""

import os
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from bazzite_scheduler.engine.model import TriggerSettings, WorkflowType
from bazzite_scheduler.storage.folder_state import FolderStateStore
from bazzite_scheduler.triggers.folder import new_names
from tests.unit.builders import make_workflow


def test_check_50000_entries_in_under_one_second(tmp_path: Path) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    for index in range(50_000):
        (folder / f"item-{index:05d}").touch()
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": str(folder), "settle_seconds": 5, "include_hidden": False},
        ),
    )
    store = FolderStateStore(tmp_path)
    store.reset(workflow)
    (folder / "item-00000").rename(folder / "new-arrival")

    started = perf_counter()
    baseline = store.load(workflow.id)
    assert baseline is not None and baseline.names is not None
    with os.scandir(folder) as entries:
        present = {entry.name for entry in entries}
    added = new_names(present, baseline.names, include_hidden=baseline.include_hidden)
    store.save(workflow.id, replace(baseline, names=frozenset(present)))
    elapsed = perf_counter() - started

    assert added == {"new-arrival"}
    checked = store.load(workflow.id)
    assert checked is not None and checked.names is not None
    assert len(checked.names) == 50_000
    assert "item-00000" not in checked.names
    assert "new-arrival" in checked.names
    assert elapsed < 1, f"Baseline check took {elapsed:.3f} seconds"
