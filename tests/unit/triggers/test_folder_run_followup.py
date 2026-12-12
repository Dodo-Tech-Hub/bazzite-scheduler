"""Follow-up checks keep completed inputs and direct outputs out of the next batch."""

from datetime import timedelta
from pathlib import Path

import pytest

from bazzite_scheduler.engine.events import ActionFinished, RunStarted
from bazzite_scheduler.engine.hooks import Quiet, RunWith
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ItemList,
    Kind,
    RunResult,
    Trigger,
    TriggerSettings,
    WorkflowType,
)
from bazzite_scheduler.storage.folder_state import FolderStateStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import folder_run
from tests.unit.builders import START, make_record, make_workflow


@pytest.mark.parametrize(
    ("result", "restart"),
    [
        (RunResult.SUCCEEDED, False),
        (RunResult.FAILED, False),
        (RunResult.STOPPED, False),
        (RunResult.SUCCEEDED, True),
    ],
)
def test_followup_processes_arrivals_without_replaying_inputs_or_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: RunResult, restart: bool
) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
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
    clock = 0.0

    def sleep(delay: float) -> None:
        nonlocal clock
        clock += delay

    notices = []
    monkeypatch.setattr(
        folder_run, "send_run_failed", lambda _, record: notices.append(record)
    )
    monkeypatch.setattr(folder_run, "notify_run_started", lambda *_: None)
    hooks = folder_run.FolderRunHooks(
        store=store, state=state, clock=lambda: clock, sleep=sleep, can_ask=False
    )
    (folder / "first").touch()
    assert hooks.before_start(workflow, NO_ITEMS, START) == RunWith(
        ItemList.of(Kind.FILE, [str(folder / "first")])
    )
    hooks.on_event(
        RunStarted("one", START, workflow.id, workflow.name, Trigger.FOLDER_CHANGE, 2)
    )
    (folder / "generated").touch()
    (folder / "incoming").mkdir()
    (folder / "incoming" / "nested").touch()
    (folder / "text-output").touch()
    hooks.on_event(
        ActionFinished(
            "one",
            START,
            0,
            0,
            ItemList.of(
                Kind.FILE,
                [
                    str(folder / "generated"),
                    str(folder / "incoming" / "nested"),
                    str(tmp_path / "outside"),
                ],
            ),
        )
    )
    hooks.on_event(
        ActionFinished(
            "one", START, 1, 0, ItemList.of(Kind.TEXT, [str(folder / "text-output")])
        )
    )
    record = make_record(workflow.id, result=result)
    assert hooks.after_run(workflow, RunOutcome(record, None, 0))
    assert notices == ([record] if result is RunResult.FAILED else [])
    snapshot = state.load(workflow.id)
    assert snapshot is not None and snapshot.names == frozenset({"first", "generated"})

    expected = [str(folder / "incoming"), str(folder / "text-output")]
    if restart:
        (folder / "while-off").touch()
        expected.append(str(folder / "while-off"))
        hooks = folder_run.FolderRunHooks(
            store=WorkflowStore(store.root),
            state=FolderStateStore(tmp_path),
            clock=lambda: clock,
            sleep=sleep,
            can_ask=False,
        )
    later = START + timedelta(seconds=5)
    assert hooks.before_start(workflow, NO_ITEMS, later) == RunWith(
        ItemList.of(Kind.FILE, expected)
    )
    hooks.on_event(
        RunStarted("two", later, workflow.id, workflow.name, Trigger.FOLDER_CHANGE, 0)
    )
    assert hooks.after_run(workflow, RunOutcome(None, None, 0))
    assert isinstance(hooks.before_start(workflow, NO_ITEMS, later), Quiet)
