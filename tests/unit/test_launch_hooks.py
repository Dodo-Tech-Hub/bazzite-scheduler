"""Trigger hooks in `start_run` (research R20, contracts/runner-events.md)."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

import pytest

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import RunContext, Settings
from bazzite_scheduler.engine.hooks import (
    RUN,
    WAIT_AND_RUN,
    Fail,
    Quiet,
    RunWith,
    Skip,
    StartDecision,
)
from bazzite_scheduler.engine.launch import RunOutcome, start_run
from bazzite_scheduler.engine.model import (
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trigger,
    Trust,
    Workflow,
)
from bazzite_scheduler.storage.active import RunLock
from bazzite_scheduler.storage.workflows import WorkflowStore
from tests.unit.builders import STAMP, make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry


@dataclass
class Hooks:
    decision: StartDecision | Exception = RUN
    again: bool | Exception = False
    calls: list[str] = field(default_factory=list)
    seen: list[events.Event] = field(default_factory=list)
    outcomes: list[RunOutcome] = field(default_factory=list)

    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        self.calls.append("before_start")
        if isinstance(self.decision, Exception):
            raise self.decision
        return self.decision

    def on_event(self, event: events.Event) -> None:
        self.seen.append(event)

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool:
        self.calls.append("after_run")
        self.outcomes.append(outcome)
        if isinstance(self.again, Exception):
            raise self.again
        return self.again


def stored() -> str:
    workflow = make_workflow([make_action("test.echo")])
    WorkflowStore().save(workflow)
    return workflow.id


def go(
    workflow_id: str,
    hooks: Hooks,
    observers: list[Callable[[events.Event], None]] | None = None,
    *,
    trigger: Trigger = Trigger.FOLDER_CHANGE,
) -> tuple[RunOutcome, list[ItemList]]:
    received: list[ItemList] = []

    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        received.append(items)
        return items

    outcome = start_run(
        workflow_id,
        registry=make_registry(make_definition("test.echo", run=run)),
        trigger=trigger,
        items=ItemList.of(Kind.TEXT, ["caller"]),
        hooks=hooks,
        observers=observers or [],
    )
    return outcome, received


def test_run_decision_runs_and_calls_after_run() -> None:
    hooks = Hooks()
    outcome, received = go(stored(), hooks)
    assert outcome.exit_code == 0 and received == [ItemList.of(Kind.TEXT, ["caller"])]
    assert hooks.calls == ["before_start", "after_run"]
    assert outcome.again is False


def test_run_with_replaces_the_input_items() -> None:
    hooks = Hooks(RunWith(ItemList.of(Kind.TEXT, ["from hook"])))
    outcome, received = go(stored(), hooks)
    assert received == [ItemList.of(Kind.TEXT, ["from hook"])]
    assert outcome.record is not None
    assert outcome.record.input == ItemList.of(Kind.TEXT, ["from hook"])


def test_skip_already_running_exits_7_and_other_reasons_exit_0() -> None:
    workflow_id = stored()
    outcome, received = go(workflow_id, Hooks(Skip("already_running", "Busy.")))
    assert received == [] and outcome.exit_code == 7
    assert outcome.record is not None
    assert (outcome.record.result, outcome.record.reason) == (
        RunResult.SKIPPED,
        Reason.ALREADY_RUNNING,
    )
    hooks = Hooks(Skip("loop_guard", "Loop."))
    outcome, _ = go(workflow_id, hooks)
    assert outcome.exit_code == 0 and outcome.record is not None
    assert outcome.record.reason is Reason.LOOP_GUARD
    assert hooks.calls == ["before_start", "after_run"]  # after_run also for a Skip


def test_fail_gives_exit_1_with_its_reason() -> None:
    hooks = Hooks(Fail("nothing_selected", "Nothing is selected."))
    outcome, received = go(stored(), hooks)
    assert received == [] and outcome.exit_code == 1
    assert outcome.record is not None
    assert (outcome.record.result, outcome.record.reason, outcome.record.message) == (
        RunResult.FAILED,
        Reason.NOTHING_SELECTED,
        "Nothing is selected.",
    )
    assert hooks.calls[-1] == "after_run"


def test_quiet_writes_no_record_and_skips_after_run() -> None:
    workflow_id = stored()
    hooks = Hooks(Quiet("Not now."))
    outcome, received = go(workflow_id, hooks)
    assert (outcome.record, outcome.exit_code, outcome.quiet_message) == (
        None,
        0,
        "Not now.",
    )
    assert received == [] and hooks.calls == ["before_start"]
    from bazzite_scheduler.storage.runs import RunRecordStore

    assert RunRecordStore().list(workflow_id) == []


def test_wait_and_run_waits_for_the_lock() -> None:
    workflow_id = stored()
    lock = RunLock(workflow_id)
    assert lock.acquire("other", STAMP)
    threading.Timer(0.8, lock.release).start()  # longer than the 0.5 s retry of RUN
    started = time.monotonic()
    outcome, received = go(workflow_id, Hooks(WAIT_AND_RUN))
    assert outcome.exit_code == 0 and len(received) == 1
    assert time.monotonic() - started >= 0.7


def test_run_does_not_wait_longer_than_the_retry() -> None:
    workflow_id = stored()
    lock = RunLock(workflow_id)
    assert lock.acquire("other", STAMP)
    outcome, _ = go(workflow_id, Hooks(RUN))
    lock.release()
    assert outcome.exit_code == 7


def test_order_of_steps() -> None:
    order: list[str] = []
    hooks = Hooks()
    workflow_id = stored()
    original = hooks.before_start

    def before_start(
        workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        order.append("before_start")
        return original(workflow, items, now)

    hooks.before_start = before_start  # type: ignore[method-assign]
    go(workflow_id, hooks, [lambda e: order.append(type(e).__name__)])
    assert order[0] == "before_start"  # after load, check, and trust
    assert order[1] == "RunStarted" and order[-1] == "RunFinished"


def test_untrusted_is_refused_before_the_hook_is_asked() -> None:
    workflow = make_workflow([make_action("test.echo")], trust=Trust.UNTRUSTED)
    WorkflowStore().save(workflow)
    hooks = Hooks()
    outcome, _ = go(workflow.id, hooks)
    assert outcome.exit_code == 6 and hooks.calls == []


def test_on_event_comes_after_the_callers_observers() -> None:
    order: list[str] = []
    hooks = Hooks()
    hooks.on_event = lambda event: order.append("hook")  # type: ignore[method-assign]
    go(stored(), hooks, [lambda e: order.append("caller")])
    assert order[:2] == ["caller", "hook"]
    assert (
        len(hooks.seen) == 0
    )  # replaced above, the real one is covered by the next test


def test_on_event_gets_every_event() -> None:
    hooks = Hooks()
    go(stored(), hooks)
    names = [type(e).__name__ for e in hooks.seen]
    assert names[0] == "RunStarted" and names[-1] == "RunFinished"


def test_after_run_result_is_again() -> None:
    outcome, _ = go(stored(), Hooks(again=True))
    assert outcome.again is True


def test_a_raising_before_start_is_logged_and_treated_as_run() -> None:
    hooks = Hooks(decision=RuntimeError("boom"))
    outcome, received = go(stored(), hooks, trigger=Trigger.SCHEDULE)
    assert outcome.exit_code == 0 and len(received) == 1
    assert outcome.record is not None
    errors = [e for e in outcome.record.log if e.level.value == "error"]
    assert [e.message for e in errors] == ["The trigger hook failed: RuntimeError"]
    assert errors[0].action_index is None


def test_a_raising_after_run_never_changes_the_result() -> None:
    outcome, _ = go(stored(), Hooks(again=RuntimeError("boom")))
    assert outcome.exit_code == 0 and outcome.again is False


@pytest.mark.parametrize(
    "decision", [RuntimeError("boom"), Skip("no_such_reason", "x")]
)
def test_folder_hook_errors_block_the_run(decision: StartDecision | Exception) -> None:
    outcome, received = go(stored(), Hooks(decision))
    assert received == []
    assert outcome.exit_code == 3
    assert outcome.record is not None
    assert outcome.record.reason is Reason.CANNOT_LOAD
    assert any(
        entry.message.startswith("The trigger hook failed:")
        for entry in outcome.record.log
    )
