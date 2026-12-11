"""Folder checks establish a quiet baseline and wait for stable arrivals."""

from dataclasses import replace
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


@pytest.mark.parametrize(
    "change", ["pause", "delete", "type", "folder", "include_hidden"]
)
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
        elif change == "delete":
            store.path(workflow.id).unlink()
        elif change == "type":
            store.save(
                replace(workflow, type=WorkflowType.MANUAL, trigger=TriggerSettings())
            )
        else:
            settings = dict(workflow.trigger.folder or {})
            if change == "folder":
                settings["path"] = str(tmp_path / "different")
            else:
                settings["include_hidden"] = True
            store.save(
                replace(workflow, trigger=replace(workflow.trigger, folder=settings))
            )

    hooks = FolderRunHooks(store=store, state=state, sleep=change_workflow)
    assert hooks.before_start(workflow, NO_ITEMS, START) == Quiet(
        f'"{workflow.name}" has no active folder watch; nothing to do.'
    )


@pytest.mark.parametrize("stale_setting", ["path", "include_hidden"])
def test_changed_folder_settings_take_a_quiet_baseline(
    tmp_path: Path, stale_setting: str
) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    (folder / "existing").touch()
    settings = {"path": str(folder), "include_hidden": False, "settle_seconds": 2}
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(enabled=True, notify_on_failure=True, folder=settings),
    )
    store = WorkflowStore(tmp_path / "workflows")
    store.save(workflow)
    state = FolderStateStore(tmp_path)
    state.reset(
        replace(
            workflow,
            trigger=replace(
                workflow.trigger,
                folder={
                    **settings,
                    stale_setting: str(tmp_path / "old")
                    if stale_setting == "path"
                    else True,
                },
            ),
        )
    )
    hooks = FolderRunHooks(store=store, state=state)
    decision = hooks.before_start(workflow, NO_ITEMS, START)
    assert isinstance(decision, Quiet) and "remembered" in decision.message
    saved = state.load(workflow.id)
    assert saved is not None
    assert saved.folder == folder
    assert not saved.include_hidden
    assert saved.names == frozenset({"existing"})


@pytest.mark.parametrize("include_hidden", [False, True])
def test_temporary_names_and_completed_downloads(
    tmp_path: Path, include_hidden: bool
) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={
                "path": str(folder),
                "settle_seconds": 2,
                "include_hidden": include_hidden,
            },
        ),
    )
    store = WorkflowStore(tmp_path / "workflows")
    store.save(workflow)
    state = FolderStateStore(tmp_path)
    state.reset(workflow)
    elapsed = 0.0
    names = (".hidden", "notes.txt~", "movie.mkv.part")
    for name in names:
        (folder / name).touch()

    def sleep(delay: float) -> None:
        nonlocal elapsed
        elapsed += delay

    hooks = FolderRunHooks(store=store, state=state, clock=lambda: elapsed, sleep=sleep)
    decision = hooks.before_start(workflow, NO_ITEMS, START)
    if include_hidden:
        assert decision == RunWith(
            ItemList.of(Kind.FILE, [str(folder / name) for name in sorted(names)])
        )
    else:
        assert isinstance(decision, Quiet)
        finished = folder / "movie.mkv"
        (folder / "movie.mkv.part").rename(finished)
        assert hooks.before_start(workflow, NO_ITEMS, START) == RunWith(
            ItemList.of(Kind.FILE, [str(finished)])
        )


@pytest.mark.parametrize("symlink", [False, True])
def test_subfolders_settle_recursively_and_symlinks_settle_independently(
    tmp_path: Path, symlink: bool
) -> None:
    folder = tmp_path / "watched"
    existing = folder / "existing"
    existing.mkdir(parents=True)
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": str(folder), "settle_seconds": 2, "include_hidden": False},
        ),
    )
    store = WorkflowStore(tmp_path / "workflows")
    store.save(workflow)
    state = FolderStateStore(tmp_path)
    state.reset(workflow)

    elapsed = 0.0
    arrival = folder / "arrival"
    if symlink:
        target = tmp_path / "target"
        target.mkdir()
        arrival.symlink_to(target, target_is_directory=True)
    else:
        arrival.mkdir()
        target = arrival
    growing = target / "growing"
    growing.touch()

    def sleep(delay: float) -> None:
        nonlocal elapsed
        elapsed += delay
        if elapsed <= 3:
            with growing.open("ab") as stream:
                stream.write(b"x")
            (existing / f"new-{elapsed}").touch()

    hooks = FolderRunHooks(store=store, state=state, clock=lambda: elapsed, sleep=sleep)
    assert hooks.before_start(workflow, NO_ITEMS, START) == RunWith(
        ItemList.of(Kind.FILE, [str(arrival)])
    )
    assert elapsed == (2 if symlink else 5)


@pytest.mark.parametrize("inactive", ["manual", "paused", "deleted"])
def test_inactive_folder_check_never_establishes_a_baseline(
    tmp_path: Path, inactive: str
) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    (folder / "existing").touch()
    trigger = TriggerSettings(
        enabled=inactive != "paused",
        notify_on_failure=True,
        folder={"path": str(folder), "settle_seconds": 2, "include_hidden": False},
    )
    workflow = make_workflow(
        type=WorkflowType.MANUAL
        if inactive == "manual"
        else WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings() if inactive == "manual" else trigger,
    )
    store = WorkflowStore(tmp_path / "workflows")
    if inactive != "deleted":
        store.save(workflow)
    state = FolderStateStore(tmp_path)
    hooks = FolderRunHooks(store=store, state=state)

    assert hooks.before_start(workflow, NO_ITEMS, START) == Quiet(
        f'"{workflow.name}" has no active folder watch; nothing to do.'
    )
    assert state.load(workflow.id) is None
