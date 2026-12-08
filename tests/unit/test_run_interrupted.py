"""Crash recovery: an unfinished record reads as interrupted (FR-043, research R11)."""

import json

from bazzite_scheduler.actions.testing import EMIT_TEXT
from bazzite_scheduler.engine.launch import start_run
from bazzite_scheduler.engine.model import Reason, RunRecord, RunResult, Trigger
from bazzite_scheduler.storage.active import RunLock
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from tests.unit.builders import STAMP, emit_text, make_record, make_workflow, new_id
from tests.unit.fake_actions import make_registry


def unfinished(workflow_id: str) -> RunRecord:
    return make_record(workflow_id, ended=None, result=None)


def test_list_shows_an_unfinished_record_as_interrupted() -> None:
    workflow_id = new_id()
    runs = RunRecordStore()
    record = unfinished(workflow_id)
    runs.create(record)
    (shown,) = runs.list(workflow_id)
    assert (shown.result, shown.reason) == (RunResult.FAILED, Reason.INTERRUPTED)
    assert shown.ended is not None
    assert shown.message == "The run was interrupted before it finished."


def test_a_record_of_the_run_holding_the_lock_is_still_running() -> None:
    workflow_id = new_id()
    runs = RunRecordStore()
    record = unfinished(workflow_id)
    runs.create(record)
    lock = RunLock(workflow_id)
    assert lock.acquire(record.run_id, STAMP)
    (shown,) = runs.list(workflow_id)
    assert shown.result is None
    lock.release()
    assert runs.list(workflow_id)[0].result is RunResult.FAILED


def test_the_next_run_finalizes_the_record_on_disk() -> None:
    workflow = make_workflow([emit_text("a")])
    WorkflowStore().save(workflow)
    runs = RunRecordStore()
    old = unfinished(workflow.id)
    runs.create(old)
    outcome = start_run(
        workflow.id,
        registry=make_registry(EMIT_TEXT),
        trigger=Trigger.COMMAND_LINE,
        runs=runs,
    )
    assert outcome.exit_code == 0
    stored = [
        json.loads(p.read_text())
        for p in (runs.root / workflow.id).glob("*.json")
        if old.run_id in p.name
    ]
    assert stored[0]["result"] == "failed" and stored[0]["reason"] == "interrupted"
    assert stored[0]["ended"] is not None


def test_a_run_never_finalizes_its_own_record() -> None:
    workflow = make_workflow([emit_text("a")])
    WorkflowStore().save(workflow)
    outcome = start_run(
        workflow.id, registry=make_registry(EMIT_TEXT), trigger=Trigger.COMMAND_LINE
    )
    assert outcome.record is not None and outcome.record.result is RunResult.SUCCEEDED
