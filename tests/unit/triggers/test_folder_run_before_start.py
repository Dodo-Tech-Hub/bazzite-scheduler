"""Folder checks establish a quiet baseline and wait for stable arrivals."""

from pathlib import Path

import pytest

from bazzite_scheduler.engine.hooks import Quiet, RunWith
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ItemList,
    Kind,
    TriggerSettings,
    WorkflowType,
)
from bazzite_scheduler.storage.folder_state import FolderStateStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers.folder_run import FolderRunHooks
from tests.unit.builders import START, make_workflow


def test_baseline_and_sorted_batch(tmp_path: Path) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    (folder / "existing").touch()
    store = WorkflowStore(tmp_path / "workflows")
    state = FolderStateStore(tmp_path)
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": str(folder), "settle_seconds": 2, "include_hidden": False},
        ),
    )
    store.save(workflow)
    clock = 0.0

    def sleep(delay: float) -> None:
        nonlocal clock
        clock += delay

    hooks = FolderRunHooks(store=store, state=state, clock=lambda: clock, sleep=sleep)
    baseline = hooks.before_start(workflow, NO_ITEMS, START)
    assert isinstance(baseline, Quiet) and "remembered" in baseline.message
    empty = hooks.before_start(workflow, NO_ITEMS, START)
    assert isinstance(empty, Quiet) and "nothing new" in empty.message

    for name in ("z", "a", "copy.part"):
        (folder / name).touch()
    assert hooks.before_start(workflow, NO_ITEMS, START) == RunWith(
        ItemList.of(Kind.FILE, [str(folder / "a"), str(folder / "z")])
    )
    assert clock == 2


@pytest.mark.parametrize("change", ["pause", "delete"])
def test_saved_workflow_change_interrupts_a_pending_batch(
    tmp_path: Path, change: str
) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    store = WorkflowStore(tmp_path / "workflows")
    state = FolderStateStore(tmp_path)
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": str(folder), "settle_seconds": 2, "include_hidden": False},
        ),
    )
    store.save(workflow)
    state.reset(workflow)
    (folder / "new").touch()

    def change_workflow(_delay: float) -> None:
        if change == "pause":
            store.update_fields(workflow.id, enabled=False)
        else:
            store.path(workflow.id).unlink()

    hooks = FolderRunHooks(store=store, state=state, sleep=change_workflow)
    assert hooks.before_start(workflow, NO_ITEMS, START) == Quiet(
        f'"{workflow.name}" has no active folder watch; nothing to do.'
    )
