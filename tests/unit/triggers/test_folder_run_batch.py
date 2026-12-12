"""Folder arrivals are grouped and checked again after a run."""

from datetime import timedelta
from pathlib import Path

import pytest

from bazzite_scheduler.engine.events import RunStarted
from bazzite_scheduler.engine.hooks import Quiet, RunWith
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ItemList,
    Kind,
    Trigger,
    TriggerSettings,
    WorkflowType,
)
from bazzite_scheduler.storage.folder_state import FolderStateStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import folder_run
from tests.unit.builders import START, make_workflow


@pytest.mark.parametrize("second_arrival", [3, 10])
def test_arrivals_within_the_settle_window_form_one_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second_arrival: int
) -> None:
    watched = tmp_path / "watched"
    watched.mkdir()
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
    groups = [
        [watched / f"{index:03d}" for index in range(start, start + 100)]
        for start in (0, 100)
    ]
    for path in reversed(groups[0]):
        path.touch()
    transient = watched / "removed-before-settling"
    transient.touch()
    elapsed = 0.0

    def sleep(delay: float) -> None:
        nonlocal elapsed
        elapsed += delay
        if elapsed == 1:
            transient.unlink()
        if elapsed == second_arrival:
            for path in reversed(groups[1]):
                path.touch()

    monkeypatch.setattr(folder_run, "notify_run_started", lambda *_: None)
    hooks = folder_run.FolderRunHooks(
        store=store, state=state, clock=lambda: elapsed, sleep=sleep, can_ask=False
    )

    def run_batch(paths: list[Path], run_id: str) -> None:
        now = START + timedelta(seconds=elapsed)
        assert hooks.before_start(workflow, NO_ITEMS, now) == RunWith(
            ItemList.of(Kind.FILE, [str(path) for path in paths])
        )
        hooks.on_event(
            RunStarted(
                run_id,
                START + timedelta(seconds=elapsed),
                workflow.id,
                workflow.name,
                Trigger.FOLDER_CHANGE,
                0,
            )
        )
        assert hooks.after_run(workflow, RunOutcome(None, None, 0))

    if second_arrival == 3:
        run_batch(groups[0] + groups[1], "one")
    else:
        run_batch(groups[0], "one")
        while elapsed < second_arrival:
            sleep(1)
        run_batch(groups[1], "two")
    assert isinstance(hooks.before_start(workflow, NO_ITEMS, START), Quiet)
