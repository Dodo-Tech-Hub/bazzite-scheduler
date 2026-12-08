from collections.abc import Callable
from pathlib import Path

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import (
    FieldType,
    RunContext,
    SettingField,
    Settings,
)
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ActionOutcome,
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.runner import Runner, RunSummary
from tests.unit.builders import make_action, make_workflow, new_id
from tests.unit.fake_actions import (
    any_in_any_out,
    crashing,
    logging_setting,
    make_definition,
    make_registry,
    raising,
)


def run(
    workflow: Workflow,
    *definitions: object,
    items: ItemList = NO_ITEMS,
    observers: list[Callable[[events.Event], None]] | None = None,
) -> RunSummary:
    registry = make_registry(*definitions)  # type: ignore[arg-type]
    sink = EventSink(observers or [])
    return Runner(registry).run(
        workflow,
        run_id=new_id(),
        trigger=Trigger.COMMAND_LINE,
        items=items,
        working_dir=Path.home(),
        sink=sink,
    )


def emit_two(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    ctx.log("hello")
    return ItemList.of(Kind.TEXT, ["a", "b"])


EMIT = make_definition("test.emit", name="Emit", accepts=frozenset(), run=emit_two)


def test_runs_actions_in_order_and_succeeds() -> None:
    workflow = make_workflow(
        actions=[make_action("test.emit"), make_action("test.any")]
    )
    summary = run(workflow, EMIT, any_in_any_out())
    assert summary.result is RunResult.SUCCEEDED
    assert summary.reason is None
    assert summary.output == ItemList.of(Kind.TEXT, ["a", "b"])
    assert [a.outcome for a in summary.actions] == [ActionOutcome.SUCCEEDED] * 2


def test_per_action_log_fields() -> None:
    workflow = make_workflow(actions=[make_action("test.emit", id=new_id())])
    summary = run(workflow, EMIT)
    [log] = summary.actions
    assert log.index == 0
    assert log.definition == "test.emit"
    assert log.name == "Emit"
    assert log.started is not None
    assert log.ended is not None
    assert log.duration_ms is not None
    assert log.duration_ms >= 0
    assert log.input_count == 0
    assert log.output_count == 2
    assert log.message is None
    assert log.action_id == workflow.actions[0].id


def test_stops_at_the_first_action_error_and_marks_the_rest_not_run() -> None:
    workflow = make_workflow(
        actions=[
            make_action("test.emit"),
            make_action("test.raise"),
            make_action("test.emit"),
        ]
    )
    summary = run(workflow, EMIT, raising("It broke."))
    assert summary.result is RunResult.FAILED
    assert summary.reason is Reason.ACTION_FAILED
    assert summary.message == 'Action 2 "Raises" failed: It broke.'
    assert summary.output is None
    assert [a.outcome for a in summary.actions] == [
        ActionOutcome.SUCCEEDED,
        ActionOutcome.FAILED,
        ActionOutcome.NOT_RUN,
    ]
    assert summary.actions[1].message == "It broke."
    assert summary.actions[2].started is None
    assert summary.actions[2].duration_ms is None


def test_unexpected_exception_becomes_an_internal_error() -> None:
    workflow = make_workflow(actions=[make_action("test.crash")])
    summary = run(workflow, crashing())
    assert summary.result is RunResult.FAILED
    assert (
        summary.actions[0].message == "The action stopped because of an internal error."
    )
    assert "secret internal detail" not in str(summary)
    levels = [(e.level.value, e.message) for e in summary.log]
    assert ("error", "Internal error: RuntimeError") in levels


def test_event_order() -> None:
    seen: list[events.Event] = []
    workflow = make_workflow(
        actions=[
            make_action("test.emit"),
            make_action("test.raise"),
            make_action("test.emit"),
        ]
    )
    run(workflow, EMIT, raising("no"), observers=[seen.append])
    names = [type(e).__name__ for e in seen]
    assert names == [
        "RunStarted",
        "ActionStarted",
        "LogEntry",
        "ActionFinished",
        "ActionStarted",
        "ActionFailed",
    ]
    started = seen[0]
    assert isinstance(started, events.RunStarted)
    assert started.action_count == 3
    assert started.workflow_name == workflow.name
    assert started.trigger is Trigger.COMMAND_LINE
    action_started = seen[1]
    assert isinstance(action_started, events.ActionStarted)
    assert (action_started.index, action_started.name, action_started.input_count) == (
        0,
        "Emit",
        0,
    )
    finished = seen[3]
    assert isinstance(finished, events.ActionFinished)
    assert finished.output.values == ("a", "b")
    failed = seen[5]
    assert isinstance(failed, events.ActionFailed)
    assert failed.message == "no"
    assert all(e.run_id == seen[0].run_id for e in seen)


def test_log_entries_reach_events_and_the_run_log() -> None:
    seen: list[events.Event] = []
    workflow = make_workflow(actions=[make_action("test.emit")])
    summary = run(workflow, EMIT, observers=[seen.append])
    entries = [e for e in seen if isinstance(e, events.LogEntry)]
    assert [(e.index, e.depth, e.message) for e in entries] == [(0, 0, "hello")]
    assert [(e.action_index, e.depth, e.message) for e in summary.log] == [
        (0, 0, "hello")
    ]


def test_empty_workflow_succeeds_with_the_trigger_items() -> None:
    items = ItemList.of(Kind.TEXT, ["x"])
    summary = run(make_workflow(), items=items)
    assert summary.result is RunResult.SUCCEEDED
    assert summary.output == items
    assert summary.actions == ()


def test_disabled_actions_are_skipped() -> None:
    seen: list[events.Event] = []
    workflow = make_workflow(
        actions=[make_action("test.emit"), make_action("test.any", disabled=True)]
    )
    summary = run(workflow, EMIT, any_in_any_out(), observers=[seen.append])
    assert summary.actions[1].outcome is ActionOutcome.SKIPPED
    assert summary.output == ItemList.of(Kind.TEXT, ["a", "b"])
    assert any(isinstance(e, events.ActionSkipped) and e.index == 1 for e in seen)


def test_an_observer_that_raises_is_logged_once_and_removed() -> None:
    calls: list[events.Event] = []

    def bad(event: events.Event) -> None:
        calls.append(event)
        raise RuntimeError("observer bug")

    good: list[events.Event] = []
    workflow = make_workflow(actions=[make_action("test.emit")])
    summary = run(workflow, EMIT, observers=[bad, good.append])
    assert summary.result is RunResult.SUCCEEDED
    assert len(calls) == 1
    assert len(good) > 3
    errors = [e for e in summary.log if e.level.value == "error"]
    assert len(errors) == 1
    assert errors[0].action_index is None


def test_settings_reach_the_action() -> None:
    definition = logging_setting()
    workflow = make_workflow(actions=[make_action("test.log", {"text": "hi"})])
    summary = run(workflow, definition)
    assert [e.message for e in summary.log] == ["setting=hi"]


def test_defaults_fill_missing_settings() -> None:
    definition = make_definition(
        "test.defaults",
        settings=(SettingField(key="n", label="N", type=FieldType.NUMBER, default=7),),
        run=lambda items, settings, ctx: ItemList.of(Kind.TEXT, [str(settings["n"])]),
    )
    summary = run(make_workflow(actions=[make_action("test.defaults")]), definition)
    assert summary.output == ItemList.of(Kind.TEXT, ["7"])
