"""`ctx.run_workflow` and `ctx.mark_secret` (contracts/action-definition.md, Nested runs)."""

from pathlib import Path

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    FieldType,
    RunContext,
    SettingField,
    Settings,
)
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    Action,
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trigger,
    Trust,
    Workflow,
)
from bazzite_scheduler.engine.runner import Runner, RunSummary
from bazzite_scheduler.storage.workflows import WorkflowStore
from tests.unit.builders import make_action, make_workflow, new_id
from tests.unit.fake_actions import make_definition, make_registry

FLOW = SettingField("flow", "Workflow", FieldType.WORKFLOW, "")


def run_workflow_action() -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        return ctx.run_workflow(str(settings["flow"]), items)

    return make_definition("test.flow", name="Flow", settings=(FLOW,), run=run)


def say(text: str = "child says hi") -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.log(text)
        return ItemList.of(Kind.TEXT, [text])

    return make_definition("test.say", name="Say", run=run)


def flow(target: Workflow) -> Action:
    return make_action("test.flow", {"flow": target.id})


def go(
    workflow: Workflow,
    known: list[Workflow],
    *definitions: ActionDefinition,
) -> tuple[RunSummary, list[events.Event]]:
    by_id = {w.id: w for w in known}

    def load(workflow_id: str) -> Workflow:
        if workflow_id not in by_id:
            raise ActionError(f'The workflow "{workflow_id}" was not found.')
        return by_id[workflow_id]

    seen: list[events.Event] = []
    summary = Runner(make_registry(run_workflow_action(), *definitions)).run(
        workflow,
        run_id=new_id(),
        trigger=Trigger.COMMAND_LINE,
        working_dir=Path.home(),
        sink=EventSink([seen.append]),
        load_workflow=load,
    )
    return summary, seen


def test_a_child_runs_inside_the_parent_and_returns_its_items() -> None:
    child = make_workflow([make_action("test.say")], name="Child flow")
    parent = make_workflow([flow(child)])
    summary, seen = go(parent, [child], say())
    assert summary.result is RunResult.SUCCEEDED
    assert summary.output == ItemList.of(Kind.TEXT, ["child says hi"])
    assert [(e.action_index, e.depth, e.message) for e in summary.log] == [
        (0, 0, "Child flow"),
        (0, 1, "child says hi"),
    ]
    assert (
        len(summary.actions) == 1
    )  # the child's actions are not in the parent's record
    assert sum(isinstance(e, events.RunStarted) for e in seen) == 1
    assert sum(isinstance(e, events.ActionStarted) for e in seen) == 1


def test_a_failing_child_fails_the_parent_action() -> None:
    child = make_workflow([make_action("test.boom")], name="Child flow")
    boom = make_definition(
        "test.boom",
        name="Boom",
        run=lambda items, settings, ctx: (_ for _ in ()).throw(
            ActionError("It broke.")
        ),
    )
    summary, _ = go(make_workflow([flow(child)]), [child], boom)
    assert (summary.result, summary.reason) == (RunResult.FAILED, Reason.ACTION_FAILED)
    assert summary.message is not None
    assert '"Child flow" failed: Action 1 "Boom" failed: It broke.' in summary.message


def test_a_cycle_fails_before_the_child_starts() -> None:
    a = make_workflow([make_action("test.say")], name="A")
    b = make_workflow([make_action("test.say")], name="B")
    a_actions = (make_action("test.flow", {"flow": b.id}),)
    b_actions = (make_action("test.flow", {"flow": a.id}),)
    a = make_workflow(a_actions, id=a.id, name="A")
    b = make_workflow(b_actions, id=b.id, name="B")
    summary, _ = go(a, [a, b], say())
    assert summary.result is RunResult.FAILED
    assert summary.message is not None and "loop" in summary.message
    assert not [e for e in summary.log if e.message == "B"]  # the child never started


def test_a_workflow_that_runs_itself_is_a_cycle() -> None:
    me = make_workflow([make_action("test.say")])
    me = make_workflow([make_action("test.flow", {"flow": me.id})], id=me.id, name="Me")
    summary, _ = go(me, [me], say())
    assert summary.result is RunResult.FAILED
    assert summary.message is not None and "loop" in summary.message


def test_a_depth_over_five_fails() -> None:
    chain: list[Workflow] = [make_workflow([make_action("test.say")], name="Leaf")]
    for level in range(6):
        chain.append(
            make_workflow(
                [make_action("test.flow", {"flow": chain[-1].id})],
                name=f"Level {level}",
            )
        )
    too_deep = chain[-1]  # 6 levels below it
    summary, _ = go(too_deep, chain, say())
    assert summary.result is RunResult.FAILED
    assert summary.message is not None and "more than 5 levels" in summary.message
    ok, _ = go(chain[-2], chain, say())  # exactly 5 below
    assert ok.result is RunResult.SUCCEEDED


def test_a_missing_target_fails_the_action() -> None:
    missing = make_workflow()
    summary, _ = go(make_workflow([flow(missing)]), [], say())
    assert summary.result is RunResult.FAILED
    assert summary.message is not None and "was not found" in summary.message


def test_without_a_loader_the_call_fails() -> None:
    parent = make_workflow([make_action("test.flow", {"flow": new_id()})])
    summary = Runner(make_registry(run_workflow_action())).run(
        parent,
        run_id=new_id(),
        trigger=Trigger.COMMAND_LINE,
        working_dir=Path.home(),
        sink=EventSink([]),
    )
    assert summary.result is RunResult.FAILED


def test_the_child_shares_the_stop_and_the_deadline() -> None:
    import time

    def slow(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        while not ctx.stop_requested():
            time.sleep(0.01)
        return items

    child = make_workflow([make_action("test.slow")], name="Child flow")
    parent = make_workflow([flow(child)], timeout_seconds=1)
    began = time.monotonic()
    summary, _ = go(
        parent, [child], make_definition("test.slow", name="Slow", run=slow)
    )
    assert time.monotonic() - began < 5
    assert (summary.result, summary.reason) == (RunResult.FAILED, Reason.TIMED_OUT)


def test_a_child_variable_secret_is_redacted_in_the_log() -> None:
    from bazzite_scheduler.engine.model import Variable

    secret = Variable("token", "hunter2", secret=True)

    def leak(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.log(f"token is {ctx.get_variable('token').text}")
        return items

    child = make_workflow(
        [make_action("test.leak")], variables=[secret], name="Child flow"
    )
    summary, _ = go(
        make_workflow([flow(child)]),
        [child],
        make_definition("test.leak", name="Leak", run=leak),
    )
    assert "hunter2" not in " ".join(e.message for e in summary.log)
    assert "[hidden]" in " ".join(e.message for e in summary.log)


def test_mark_secret_redacts_a_run_time_value_from_then_on() -> None:
    def reveal(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.log("before: abc123")
        ctx.mark_secret("abc123")
        ctx.log("after: abc123")
        return items

    summary, _ = go(
        make_workflow([make_action("test.reveal")]),
        [],
        make_definition("test.reveal", name="Reveal", run=reveal),
    )
    assert [e.message for e in summary.log] == ["before: abc123", "after: [hidden]"]


def test_an_untrusted_target_is_refused_by_the_launch_loader() -> None:
    from bazzite_scheduler.engine.launch import start_run

    store = WorkflowStore()
    target = make_workflow(
        [make_action("test.say")], name="Target", trust=Trust.UNTRUSTED
    )
    store.save(target)
    parent = make_workflow([flow(target)])
    store.save(parent)
    outcome = start_run(
        parent.id,
        registry=make_registry(run_workflow_action(), say()),
        trigger=Trigger.COMMAND_LINE,
    )
    assert outcome.exit_code == 1
    assert outcome.record is not None
    assert "has not been reviewed" in (outcome.record.message or "")
    store.set_trust(target.id)
    outcome = start_run(
        parent.id,
        registry=make_registry(run_workflow_action(), say()),
        trigger=Trigger.COMMAND_LINE,
    )
    assert outcome.exit_code == 0
