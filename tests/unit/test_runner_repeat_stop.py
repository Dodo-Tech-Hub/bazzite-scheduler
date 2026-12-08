"""RepeatRun and StopRun (contracts/action-definition.md, Result rules)."""

import time
from pathlib import Path

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    RepeatRun,
    RunContext,
    Settings,
    StopRun,
)
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    ActionOutcome,
    ItemList,
    Kind,
    RunResult,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.runner import Runner, RunSummary
from tests.unit.builders import make_action, make_workflow, new_id
from tests.unit.fake_actions import make_definition, make_registry


def go(
    workflow: Workflow, *definitions: ActionDefinition
) -> tuple[RunSummary, list[events.Event]]:
    seen: list[events.Event] = []
    summary = Runner(make_registry(*definitions)).run(
        workflow,
        run_id=new_id(),
        trigger=Trigger.COMMAND_LINE,
        working_dir=Path.home(),
        sink=EventSink([seen.append]),
    )
    return summary, seen


def looping(passes: int, passed: list[int]) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        passed.append(ctx.pass_number)
        if ctx.pass_number < passes:
            raise RepeatRun(ItemList.of(Kind.TEXT, [f"pass {ctx.pass_number + 1}"]))
        return items

    return make_definition("test.loop", name="Loop", run=run)


def test_repeat_restarts_at_the_first_action_with_the_given_items() -> None:
    passed: list[int] = []
    received: list[ItemList] = []

    def first(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        received.append(items)
        return items

    workflow = make_workflow([make_action("test.first"), make_action("test.loop")])
    summary, _ = go(
        workflow,
        make_definition("test.first", name="First", run=first),
        looping(3, passed),
    )
    assert summary.result is RunResult.SUCCEEDED
    assert passed == [1, 2, 3]
    assert [r.values for r in received][1:] == [("pass 2",), ("pass 3",)]
    assert summary.output is not None


def test_only_the_last_pass_is_kept_in_the_actions_and_every_pass_in_the_log() -> None:
    passed: list[int] = []

    def noisy(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.log(f"working on pass {ctx.pass_number}")
        return items

    workflow = make_workflow([make_action("test.noisy"), make_action("test.loop")])
    summary, seen = go(
        workflow,
        make_definition("test.noisy", name="Noisy", run=noisy),
        looping(2, passed),
    )
    assert [a.outcome for a in summary.actions] == [ActionOutcome.SUCCEEDED] * 2
    entries = [(e.action_index, e.depth, e.message) for e in summary.log]
    assert entries == [
        (0, 0, "working on pass 1"),
        (None, 0, "Pass 2"),
        (0, 1, "working on pass 2"),
    ]
    assert sum(isinstance(e, events.RunStarted) for e in seen) == 1
    assert (
        sum(isinstance(e, events.RunFinished) for e in seen) == 0
    )  # start_run emits it
    assert sum(isinstance(e, events.ActionStarted) for e in seen) == 4


def test_the_timeout_covers_all_passes() -> None:
    def slow(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        time.sleep(0.6)
        if ctx.pass_number < 10:
            raise RepeatRun(items)
        return items

    summary, _ = go(
        make_workflow([make_action("test.slow")], timeout_seconds=1),
        make_definition("test.slow", name="Slow", run=slow),
    )
    assert summary.result is RunResult.FAILED
    assert summary.message is not None and "took longer than" in summary.message


def test_stop_run_ends_the_run_stopped_with_its_message() -> None:
    def stop(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        raise StopRun("You chose Cancel.")

    workflow = make_workflow([make_action("test.stop"), make_action("test.after")])
    summary, _ = go(
        workflow,
        make_definition("test.stop", name="Stop", run=stop),
        make_definition("test.after", name="After"),
    )
    assert (summary.result, summary.reason, summary.message) == (
        RunResult.STOPPED,
        None,
        "You chose Cancel.",
    )
    assert summary.actions[1].outcome is ActionOutcome.NOT_RUN


def test_stop_run_without_a_message_says_the_run_was_stopped() -> None:
    def stop(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        raise StopRun()

    summary, _ = go(
        make_workflow([make_action("test.stop")]),
        make_definition("test.stop", name="Stop", run=stop),
    )
    assert summary.message == "The run was stopped."
