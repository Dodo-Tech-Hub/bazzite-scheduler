from pathlib import Path

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import ActionDefinition, RunContext, Settings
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

Received = list[ItemList]


def producer(name: str, kind: Kind | None, values: tuple[str, ...]) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        return ItemList.of(kind, values) if kind else ItemList.empty()

    return make_definition(
        f"test.{name}", name=name, accepts=frozenset(), provides=kind, run=run
    )


def consumer(
    name: str, accepts: set[Kind], provides: Kind | None, received: Received
) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        received.append(items)
        return items if provides else ItemList.empty()

    return make_definition(
        f"test.{name}",
        name=name,
        accepts=frozenset(accepts),
        provides=provides,
        run=run,
    )


def run(
    workflow: Workflow,
    *definitions: ActionDefinition,
    items: ItemList | None = None,
    seen: list[events.Event] | None = None,
    working_dir: Path = Path("/work"),
) -> RunSummary:
    return Runner(make_registry(*definitions)).run(
        workflow,
        run_id=new_id(),
        trigger=Trigger.COMMAND_LINE,
        items=items or ItemList.empty(),
        working_dir=working_dir,
        sink=EventSink([seen.append] if seen is not None else []),
    )


def test_a_disabled_action_passes_the_last_enabled_providers_items() -> None:
    got: Received = []
    workflow = make_workflow(
        actions=[
            make_action("test.a"),
            make_action("test.b", disabled=True),
            make_action("test.c"),
        ]
    )
    summary = run(
        workflow,
        producer("a", Kind.TEXT, ("x",)),
        producer("b", Kind.TEXT, ("never",)),
        consumer("c", {Kind.TEXT}, Kind.TEXT, got),
    )
    assert got == [ItemList.of(Kind.TEXT, ["x"])]
    assert summary.actions[1].outcome is ActionOutcome.SKIPPED


def test_ignore_input_gives_an_empty_list_and_skips_the_kind_check() -> None:
    got: Received = []
    workflow = make_workflow(
        actions=[make_action("test.a"), make_action("test.c", ignore_input=True)]
    )
    summary = run(
        workflow,
        producer("a", Kind.URL, ("https://x",)),
        consumer("c", {Kind.FILE}, Kind.FILE, got),
    )
    assert summary.result is RunResult.SUCCEEDED
    assert got == [ItemList.empty()]
    assert summary.actions[1].input_count == 0


def test_an_action_that_accepts_nothing_gets_an_empty_list() -> None:
    got: Received = []

    def run_it(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        got.append(items)
        return ItemList.empty()

    nothing = make_definition("test.n", accepts=frozenset(), run=run_it)
    workflow = make_workflow(actions=[make_action("test.a"), make_action("test.n")])
    run(workflow, producer("a", Kind.TEXT, ("x",)), nothing)
    assert got == [ItemList.empty()]


def test_an_action_that_provides_nothing_passes_an_empty_list_on() -> None:
    got: Received = []
    workflow = make_workflow(
        actions=[
            make_action("test.a"),
            make_action("test.mid"),
            make_action("test.c"),
        ]
    )
    run(
        workflow,
        producer("a", Kind.TEXT, ("x",)),
        consumer("mid", {Kind.TEXT}, None, []),
        consumer("c", {Kind.ANY}, Kind.ANY, got),
    )
    assert got == [ItemList.empty()]


def test_a_wrong_kind_returned_fails_at_that_action() -> None:
    liar = make_definition(
        "test.liar",
        name="Liar",
        accepts=frozenset(),
        provides=Kind.TEXT,
        run=lambda items, settings, ctx: ItemList.of(Kind.FILE, ["/a"]),
    )
    workflow = make_workflow(
        actions=[make_action("test.liar"), make_action("test.liar")]
    )
    summary = run(workflow, liar)
    assert summary.result is RunResult.FAILED
    assert summary.actions[0].outcome is ActionOutcome.FAILED
    assert summary.actions[1].outcome is ActionOutcome.NOT_RUN
    assert summary.actions[0].message is not None
    assert "wrong kind" in summary.actions[0].message


def test_an_any_provider_is_checked_when_the_next_action_starts() -> None:
    got: Received = []
    workflow = make_workflow(actions=[make_action("test.a"), make_action("test.c")])
    summary = run(
        workflow,
        producer("a", Kind.ANY, ()),
        consumer("c", {Kind.FILE}, Kind.FILE, got),
    )
    assert summary.result is RunResult.SUCCEEDED
    assert got == [ItemList.empty()]
    anything = make_definition(
        "test.any-mismatch",
        name="AnyMismatch",
        accepts=frozenset(),
        provides=Kind.ANY,
        run=lambda items, settings, ctx: ItemList.of(Kind.URL, ["https://x"]),
    )
    workflow = make_workflow(
        actions=[make_action("test.any-mismatch"), make_action("test.c")]
    )
    summary = run(workflow, anything, consumer("c", {Kind.FILE}, Kind.FILE, []))
    assert summary.result is RunResult.FAILED
    assert summary.actions[1].outcome is ActionOutcome.FAILED


def test_all_actions_disabled_outputs_the_trigger_items() -> None:
    items = ItemList.of(Kind.FILE, ["/a"])
    workflow = make_workflow(actions=[make_action("test.a", disabled=True)])
    summary = run(workflow, producer("a", Kind.TEXT, ("x",)), items=items)
    assert summary.output == items


def test_a_converter_emits_an_event_and_is_noted_in_the_log() -> None:
    got: Received = []
    seen: list[events.Event] = []
    workflow = make_workflow(actions=[make_action("test.a"), make_action("test.c")])
    summary = run(
        workflow,
        producer("a", Kind.TEXT, ("/tmp/a", "rel")),
        consumer("c", {Kind.FILE}, Kind.FILE, got),
        seen=seen,
    )
    assert got == [ItemList.of(Kind.FILE, ["/tmp/a", "/work/rel"])]
    assert summary.actions[1].conversion == (Kind.TEXT, Kind.FILE)
    names = [type(e).__name__ for e in seen]
    second_start = [i for i, n in enumerate(names) if n == "ActionStarted"][1]
    assert names.index("ConversionApplied") == second_start + 1
    conversion = next(e for e in seen if isinstance(e, events.ConversionApplied))
    assert (conversion.index, conversion.from_kind, conversion.to_kind) == (
        1,
        Kind.TEXT,
        Kind.FILE,
    )
    assert any("text to file" in e.message for e in summary.log)


def test_file_to_text_is_relabelled_without_a_converter() -> None:
    got: Received = []
    seen: list[events.Event] = []
    workflow = make_workflow(actions=[make_action("test.a"), make_action("test.c")])
    summary = run(
        workflow,
        producer("a", Kind.FILE, ("/a", "/b")),
        consumer("c", {Kind.TEXT}, Kind.TEXT, got),
        seen=seen,
    )
    assert got == [ItemList.of(Kind.TEXT, ["/a", "/b"])]
    assert summary.actions[1].conversion is None
    assert not any(isinstance(e, events.ConversionApplied) for e in seen)


def test_a_failing_converter_fails_the_run() -> None:
    workflow = make_workflow(actions=[make_action("test.a"), make_action("test.c")])
    summary = run(
        workflow,
        producer("a", Kind.TEXT, ("https://ok", "nope")),
        consumer("c", {Kind.URL}, Kind.URL, []),
    )
    assert summary.result is RunResult.FAILED
    assert summary.message is not None
    assert "Line 2" in summary.message


def test_a_run_time_mismatch_fails_the_run() -> None:
    workflow = make_workflow(actions=[make_action("test.a"), make_action("test.c")])
    summary = run(
        workflow,
        producer("a", Kind.URL, ("https://x",)),
        consumer("c", {Kind.FILE}, Kind.FILE, []),
    )
    assert summary.result is RunResult.FAILED
    assert summary.actions[1].outcome is ActionOutcome.FAILED


def test_empty_lists_are_passed_with_no_check() -> None:
    got: Received = []
    workflow = make_workflow(actions=[make_action("test.a"), make_action("test.c")])
    summary = run(
        workflow,
        producer("a", Kind.URL, ()),
        consumer("c", {Kind.FILE}, Kind.FILE, got),
    )
    assert summary.result is RunResult.SUCCEEDED
    assert len(got) == 1
    assert got[0].values == ()
