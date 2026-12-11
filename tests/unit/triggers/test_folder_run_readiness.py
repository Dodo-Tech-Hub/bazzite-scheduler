"""Exercise the settle and give-up deadlines with a fake clock."""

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


@pytest.mark.parametrize("last_write", [20, 700])
def test_growing_file_waits_until_stable_or_is_left_out(
    tmp_path: Path, last_write: int
) -> None:
    watched = tmp_path / "watched"
    watched.mkdir()
    copy = watched / "copy"
    store = WorkflowStore(tmp_path / "workflows")
    state = FolderStateStore(tmp_path)
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": str(watched), "settle_seconds": 5, "include_hidden": False},
        ),
    )
    store.save(workflow)
    state.reset(workflow)
    clock = 0.0
    copy.touch()

    def sleep(delay: float) -> None:
        nonlocal clock
        clock += delay
        if clock <= last_write:
            with copy.open("ab") as stream:
                stream.write(b"x")

    hooks = FolderRunHooks(
        store=store, state=state, clock=lambda: clock, sleep=sleep, can_ask=False
    )
    decision = hooks.before_start(workflow, NO_ITEMS, START)
    if last_write == 20:
        assert clock == 25
        assert decision == RunWith(ItemList.of(Kind.FILE, [str(copy)]))
    else:
        assert clock == 600
        assert isinstance(decision, Quiet)
        assert "left out 1 items that kept changing for 10 minutes" in decision.message
        snapshot = state.load(workflow.id)
        assert snapshot is not None and snapshot.names == frozenset()
        assert isinstance(hooks.before_start(workflow, NO_ITEMS, START), Quiet)
        assert clock == 600
