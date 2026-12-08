"""`start_run` with the run lock, `stop_run`, `active_run` (FR-069, FR-071, research R10)."""

import fcntl
import os
import threading
import time

import pytest

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import ActionDefinition, RunContext, Settings
from bazzite_scheduler.engine.launch import (
    RunOutcome,
    StopResult,
    active_run,
    start_run,
    stop_run,
)
from bazzite_scheduler.engine.model import ItemList, Reason, RunResult, Trigger
from bazzite_scheduler.engine.runner import Runner
from bazzite_scheduler.storage.active import RunLock
from bazzite_scheduler.storage.workflows import WorkflowStore
from tests.unit.builders import STAMP, make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry


def stored(*ids: str) -> str:
    workflow = make_workflow([make_action(i) for i in ids])
    WorkflowStore().save(workflow)
    return workflow.id


def waiter(
    started: threading.Event | None = None, ignore: threading.Event | None = None
) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        if started:
            started.set()
        if ignore is not None:
            ignore.wait(30)
        while not ctx.stop_requested():
            time.sleep(0.01)
        return items

    return make_definition("test.wait", run=run)


def in_thread(
    workflow_id: str, definition: ActionDefinition
) -> tuple[threading.Thread, list[RunOutcome]]:
    result: list[RunOutcome] = []
    thread = threading.Thread(
        target=lambda: result.append(
            start_run(
                workflow_id,
                registry=make_registry(definition),
                trigger=Trigger.COMMAND_LINE,
            )
        ),
        daemon=True,
    )
    thread.start()
    return thread, result


def test_second_start_is_skipped_as_already_running() -> None:
    workflow_id = stored("test.wait")
    lock = RunLock(workflow_id)
    assert lock.acquire("someone-else", STAMP)
    seen: list[events.Event] = []
    outcome = start_run(
        workflow_id,
        registry=make_registry(waiter()),
        trigger=Trigger.COMMAND_LINE,
        observers=[seen.append],
    )
    lock.release()
    assert outcome.exit_code == 7
    assert outcome.record is not None
    assert (outcome.record.result, outcome.record.reason) == (
        RunResult.SKIPPED,
        Reason.ALREADY_RUNNING,
    )
    assert outcome.record.message == '"Test workflow" is already running.'
    assert [type(e) for e in seen] == [events.RunFinished]  # nothing ran


def test_a_short_probe_never_causes_a_refusal() -> None:
    workflow_id = stored("test.quick")
    lock = RunLock(workflow_id)  # creates the folder
    probe = os.open(lock.path, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(probe, fcntl.LOCK_SH)
    threading.Timer(0.2, lambda: fcntl.flock(probe, fcntl.LOCK_UN)).start()
    outcome = start_run(
        workflow_id,
        registry=make_registry(make_definition("test.quick")),
        trigger=Trigger.COMMAND_LINE,
    )
    os.close(probe)
    assert outcome.exit_code == 0


def test_stop_run_stops_a_run_in_the_same_process() -> None:
    workflow_id = stored("test.wait")
    assert stop_run(workflow_id) is StopResult.NOT_RUNNING
    assert active_run(workflow_id) is None
    started = threading.Event()
    thread, result = in_thread(workflow_id, waiter(started))
    assert started.wait(5)
    run_id = active_run(workflow_id)
    assert run_id
    begun = time.monotonic()
    assert stop_run(workflow_id) is StopResult.STOPPED
    assert time.monotonic() - begun < 5
    thread.join(5)
    assert result[0].exit_code == 4
    assert result[0].record is not None and result[0].record.run_id == run_id
    assert active_run(workflow_id) is None


def test_a_stop_for_an_older_run_does_not_hit_a_newer_one() -> None:
    from bazzite_scheduler.storage.active import request_stop

    workflow_id = stored("test.quick")
    request_stop(workflow_id, "an-older-run")
    outcome = start_run(
        workflow_id,
        registry=make_registry(make_definition("test.quick")),
        trigger=Trigger.COMMAND_LINE,
    )
    assert outcome.exit_code == 0


def test_still_running_when_the_run_does_not_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Runner, "ABANDON_AFTER", 30.0)
    workflow_id = stored("test.wait")
    started, ignore = threading.Event(), threading.Event()
    thread, result = in_thread(workflow_id, waiter(started, ignore))
    assert started.wait(5)
    assert stop_run(workflow_id, wait=0.3) is StopResult.STILL_RUNNING
    ignore.set()
    thread.join(5)
    assert result[0].exit_code == 4
