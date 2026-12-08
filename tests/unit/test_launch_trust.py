"""Trust before the first run (FR-056, FR-057, FR-059)."""

import json
from collections.abc import Callable
from pathlib import Path

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import RunContext, Settings
from bazzite_scheduler.engine.launch import RunOutcome, start_run
from bazzite_scheduler.engine.model import ItemList, Reason, RunResult, Trigger, Trust
from bazzite_scheduler.engine.review import ReviewSummary
from bazzite_scheduler.storage.workflows import WorkflowStore, workflow_to_dict
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry

REVIEW = "This workflow must be reviewed before it runs. Open it in Bazzite Scheduler or run it in a terminal."


def untrusted() -> str:
    workflow = make_workflow([make_action("test.x")], trust=Trust.UNTRUSTED)
    WorkflowStore().save(workflow)
    return workflow.id


def go(
    ref: str, confirm: Callable[[ReviewSummary], bool] | None = None
) -> tuple[RunOutcome, list[int], list[events.Event]]:
    seen: list[events.Event] = []
    ran: list[int] = []

    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ran.append(1)
        return items

    definition = make_definition("test.x", run=run)
    outcome = start_run(
        ref,
        registry=make_registry(definition),
        trigger=Trigger.COMMAND_LINE,
        confirm_review=confirm,
        observers=[seen.append],
    )
    return outcome, ran, seen


def test_untrusted_without_a_callback_is_refused() -> None:
    outcome, ran, seen = go(untrusted())
    assert outcome.exit_code == 6 and ran == []
    assert outcome.record is not None
    assert (outcome.record.result, outcome.record.reason) == (
        RunResult.FAILED,
        Reason.NEEDS_REVIEW,
    )
    assert outcome.record.message == REVIEW
    assert [type(e) for e in seen] == [events.RunFinished]


def test_confirming_marks_a_stored_workflow_trusted_and_runs() -> None:
    workflow_id = untrusted()
    shown: list[ReviewSummary] = []

    def confirm(summary: ReviewSummary) -> bool:
        shown.append(summary)
        return True

    outcome, ran, _ = go(workflow_id, confirm)
    assert outcome.exit_code == 0 and ran == [1]
    assert len(shown) == 1 and [e.name for e in shown[0].entries] == ["Fake"]
    assert WorkflowStore().load(workflow_id).trust is Trust.TRUSTED
    again, ran2, _ = go(workflow_id)  # trusted now: no callback needed
    assert again.exit_code == 0 and ran2 == [1]


def test_declining_exits_6_and_stays_untrusted() -> None:
    workflow_id = untrusted()
    outcome, ran, _ = go(workflow_id, lambda s: False)
    assert outcome.exit_code == 6 and ran == []
    assert WorkflowStore().load(workflow_id).trust is Trust.UNTRUSTED


def test_a_file_outside_the_store_is_untrusted_and_never_stored(tmp_path: Path) -> None:
    workflow = make_workflow([make_action("test.x")], trust=Trust.TRUSTED)
    path = tmp_path / "wf.json"
    path.write_text(json.dumps(workflow_to_dict(workflow)))
    refused, ran, _ = go(str(path))
    assert refused.exit_code == 6 and ran == []
    outcome, ran, _ = go(str(path), lambda s: True)
    assert outcome.exit_code == 0 and ran == [1]
    assert WorkflowStore().list() == []  # confirming did not store it


def test_trusted_stored_workflows_skip_the_review() -> None:
    workflow = make_workflow([make_action("test.x")])
    WorkflowStore().save(workflow)
    called: list[int] = []

    def confirm(summary: ReviewSummary) -> bool:
        called.append(1)
        return True

    outcome, ran, _ = go(workflow.id, confirm)
    assert outcome.exit_code == 0 and ran == [1] and called == []
