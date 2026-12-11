from datetime import timedelta
from pathlib import Path

import pytest

from bazzite_scheduler.engine.events import RunStarted
from bazzite_scheduler.engine.hooks import Quiet, RunWith, Skip
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    Reason,
    RunResult,
    Trigger,
    TriggerSettings,
    WorkflowType,
)
from bazzite_scheduler.storage.folder_state import FolderStateStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import folder_run, unit_sync
from tests.unit.builders import START, make_record, make_workflow


@pytest.mark.parametrize("interval", [5, 61])
def test_guard_counts_started_runs_and_pauses_in_the_rolling_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interval: int
) -> None:
    folder = tmp_path / "watched"
    folder.mkdir()
    store = WorkflowStore(tmp_path / "workflows")
    state = FolderStateStore(tmp_path)
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=False,
            folder={"path": str(folder), "settle_seconds": 2, "include_hidden": False},
        ),
    )
    store.save(workflow)
    state.reset(workflow)
    clock = 0.0

    def sleep(delay: float) -> None:
        nonlocal clock
        clock += delay

    syncs = []
    notices = []
    monkeypatch.setattr(unit_sync, "sync", lambda workflows, only: syncs.append(only))
    monkeypatch.setattr(folder_run, "notify_run_started", lambda *_: None)
    monkeypatch.setattr(
        folder_run, "send_run_failed", lambda _, record: notices.append(record)
    )
    hooks = folder_run.FolderRunHooks(
        store=store, state=state, clock=lambda: clock, sleep=sleep, can_ask=False
    )
    for index in range(11):
        started = START + timedelta(seconds=index * interval + 2)
        now = started - timedelta(seconds=2)
        assert isinstance(hooks.before_start(workflow, NO_ITEMS, now), Quiet)
        (folder / str(index)).touch()
        decision = hooks.before_start(workflow, NO_ITEMS, now)
        if index == 10 and interval == 5:
            assert decision == Skip(
                Reason.LOOP_GUARD, "Paused: it kept triggering itself."
            )
            assert store.load(workflow.id).trigger.enabled is False
            record = make_record(
                workflow.id, result=RunResult.SKIPPED, reason=Reason.LOOP_GUARD
            )
            assert not hooks.after_run(workflow, RunOutcome(record, None, 0))
            assert syncs == [workflow.id]
            assert notices == [record]
            break
        assert isinstance(decision, RunWith)
        if index == 0:
            overlap = make_record(
                workflow.id, result=RunResult.SKIPPED, reason=Reason.ALREADY_RUNNING
            )
            assert not hooks.after_run(workflow, RunOutcome(overlap, None, 0))
            snapshot = state.load(workflow.id)
            assert snapshot is not None and snapshot.recent_runs == ()
            assert isinstance(hooks.before_start(workflow, NO_ITEMS, now), RunWith)
        hooks.on_event(
            RunStarted(
                str(index),
                started,
                workflow.id,
                workflow.name,
                Trigger.FOLDER_CHANGE,
                0,
            )
        )
        assert hooks.after_run(workflow, RunOutcome(None, None, 0))

    snapshot = state.load(workflow.id)
    assert snapshot is not None
    assert len(snapshot.recent_runs) == (10 if interval == 5 else 1)
    if interval == 61:
        assert store.load(workflow.id).trigger.enabled is True
        assert not syncs and not notices
