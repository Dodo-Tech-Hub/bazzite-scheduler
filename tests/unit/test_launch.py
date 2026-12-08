import json
from pathlib import Path

import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.launch import EXIT_CODES, start_run
from bazzite_scheduler.engine.model import (
    ActionOutcome,
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trigger,
)
from bazzite_scheduler.storage.paths import state_home
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.workflows import WorkflowNotFound, WorkflowStore
from tests.unit.builders import (
    at,
    emit_text,
    make_action,
    make_record,
    make_workflow,
    new_id,
)
from tests.unit.fake_actions import make_registry, raising


def start(ref: str | Path, **options: object) -> object:
    return start_run(
        ref,
        registry=load_registry(),
        trigger=Trigger.COMMAND_LINE,
        working_dir=Path.home(),
        **options,  # type: ignore[arg-type]
    )


def test_success_writes_a_record_that_exists_from_the_start() -> None:
    workflow = make_workflow(actions=[emit_text("a\nb")])
    WorkflowStore().save(workflow)
    during: list[object] = []

    def observer(event: events.Event) -> None:
        if isinstance(event, events.RunStarted):
            during.extend(RunRecordStore().list(workflow.id))

    outcome = start_run(
        workflow.id,
        registry=load_registry(),
        trigger=Trigger.COMMAND_LINE,
        observers=[observer],
    )
    assert outcome.exit_code == 0
    assert outcome.output == ItemList.of(Kind.TEXT, ["a", "b"])
    assert outcome.record is not None
    assert outcome.record.result is RunResult.SUCCEEDED
    assert outcome.record.ended is not None
    assert outcome.record.trigger is Trigger.COMMAND_LINE
    assert outcome.record.workflow_name == workflow.name
    assert outcome.record.actions[0].outcome is ActionOutcome.SUCCEEDED
    assert len(during) == 1
    assert during[0].ended is None  # type: ignore[attr-defined]
    assert during[0].result is None  # type: ignore[attr-defined]
    assert RunRecordStore().list(workflow.id) == [outcome.record]
    assert outcome.again is False
    assert outcome.quiet_message is None


def test_unknown_reference_raises_and_writes_nothing() -> None:
    with pytest.raises(WorkflowNotFound, match="No workflow or readable file named"):
        start(new_id())
    with pytest.raises(WorkflowNotFound):
        start("/no/such/file.json")
    assert not (state_home() / "runs").exists()


def test_blocking_issues_fail_before_any_action() -> None:
    workflow = make_workflow(actions=[emit_text("a"), make_action("nope.nothing")])
    WorkflowStore().save(workflow)
    seen: list[events.Event] = []
    outcome = start_run(
        workflow.id,
        registry=load_registry(),
        trigger=Trigger.COMMAND_LINE,
        observers=[seen.append],
    )
    assert outcome.exit_code == 3
    assert outcome.output is None
    assert outcome.record is not None
    assert outcome.record.result is RunResult.FAILED
    assert outcome.record.reason is Reason.NOT_VALID
    assert outcome.record.message is not None
    assert outcome.record.message.startswith("This workflow has problems: ")
    assert [a.outcome for a in outcome.record.actions] == [ActionOutcome.NOT_RUN] * 2
    assert [type(e).__name__ for e in seen] == ["RunFinished"]


def test_a_stored_file_that_cannot_be_loaded_gets_a_failed_record() -> None:
    workflow_id = new_id()
    path = WorkflowStore().path(workflow_id)
    path.parent.mkdir(parents=True)
    path.write_text("{", encoding="utf-8")
    outcome = start(workflow_id)
    assert outcome.exit_code == 3  # type: ignore[attr-defined]
    record = outcome.record  # type: ignore[attr-defined]
    assert record.reason is Reason.CANNOT_LOAD
    assert record.workflow_id == workflow_id
    assert path.read_text(encoding="utf-8") == "{"


def test_a_file_path_outside_the_store_is_run(tmp_path: Path) -> None:
    workflow = make_workflow(actions=[emit_text("z")])
    from bazzite_scheduler.storage.workflows import workflow_to_dict

    file = tmp_path / "w.json"
    file.write_text(json.dumps(workflow_to_dict(workflow)), encoding="utf-8")
    refused = start(file)
    assert refused.exit_code == 6  # type: ignore[attr-defined]  # outside the store: needs review
    outcome = start(file, confirm_review=lambda summary: True)
    assert outcome.output == ItemList.of(Kind.TEXT, ["z"])  # type: ignore[attr-defined]


def test_an_action_failure_gives_exit_code_1_and_its_message() -> None:
    workflow = make_workflow(actions=[make_action("test.raise")])
    WorkflowStore().save(workflow)
    outcome = start_run(
        workflow.id,
        registry=make_registry(raising("It broke.")),
        trigger=Trigger.COMMAND_LINE,
    )
    assert outcome.exit_code == 1
    assert outcome.record is not None
    assert outcome.record.result is RunResult.FAILED
    assert outcome.record.reason is Reason.ACTION_FAILED
    assert outcome.record.message == 'Action 1 "Raises" failed: It broke.'


def test_retention_keeps_exactly_100_records() -> None:
    workflow = make_workflow(actions=[emit_text("a")])
    WorkflowStore().save(workflow)
    runs = RunRecordStore()
    for i in range(100):
        runs.create(
            make_record(
                workflow.id,
                started=at(-1000 + i),
                ended=at(-999 + i),
                result=RunResult.SUCCEEDED,
            )
        )
    start(workflow.id)
    assert len(runs.list(workflow.id)) == 100


def test_exit_code_table() -> None:
    assert EXIT_CODES[(RunResult.SUCCEEDED, None)] == 0
    assert EXIT_CODES[(RunResult.FAILED, Reason.ACTION_FAILED)] == 1
    assert EXIT_CODES[(RunResult.FAILED, Reason.NOT_VALID)] == 3
    assert EXIT_CODES[(RunResult.FAILED, Reason.CANNOT_LOAD)] == 3
    assert EXIT_CODES[(RunResult.STOPPED, None)] == 4
    assert EXIT_CODES[(RunResult.FAILED, Reason.TIMED_OUT)] == 5
    assert EXIT_CODES[(RunResult.FAILED, Reason.NEEDS_REVIEW)] == 6
    assert EXIT_CODES[(RunResult.SKIPPED, Reason.ALREADY_RUNNING)] == 7
