"""An unplugged drive preserves its baseline and a pending baseline stays quiet."""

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
from bazzite_scheduler.triggers import folder
from bazzite_scheduler.triggers.folder_run import FolderRunHooks
from tests.unit.builders import START, make_workflow


@pytest.mark.parametrize("starts_mounted", [False, True])
def test_drive_baseline_survives_absence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, starts_mounted: bool
) -> None:
    drives = tmp_path / "drives"
    watched = drives / "usb"
    watched.mkdir(parents=True)
    monkeypatch.setattr(folder, "DRIVE_ROOTS", (drives,))
    (watched / "original").touch()
    store = WorkflowStore(tmp_path / "workflows")
    state = FolderStateStore(tmp_path)
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": str(watched), "settle_seconds": 2, "include_hidden": False},
        ),
    )
    store.save(workflow)
    mounted = starts_mounted
    clock = 0.0

    def ismount(path: Path) -> bool:
        return path == (watched if mounted else drives)

    baseline = state.reset(workflow, ismount=ismount)
    mounted = False
    (watched / "original").unlink()

    def sleep(delay: float) -> None:
        nonlocal clock
        clock += delay

    hooks = FolderRunHooks(
        store=store,
        state=state,
        clock=lambda: clock,
        sleep=sleep,
        ismount=ismount,
        can_ask=False,
    )
    decision = hooks.before_start(workflow, NO_ITEMS, START)
    assert isinstance(decision, Quiet) and "cannot see its folder" in decision.message
    assert clock == 2
    assert state.load(workflow.id) == baseline

    # Model the same mount path resolving to a different directory after reconnect.
    watched.rename(drives / "previous-mount")
    watched.mkdir()
    (watched / "original").touch()
    (watched / "new").touch()
    assert not mounted

    def reconnect(delay: float) -> None:
        nonlocal mounted
        sleep(delay)
        mounted = True

    hooks.sleep = reconnect
    decision = hooks.before_start(workflow, NO_ITEMS, START)
    if starts_mounted:
        assert decision == RunWith(ItemList.of(Kind.FILE, [str(watched / "new")]))
    else:
        assert isinstance(decision, Quiet) and "remembered" in decision.message
        saved = state.load(workflow.id)
        assert saved is not None
        assert saved.mount_point == watched
        assert saved.names == frozenset({"original", "new"})
