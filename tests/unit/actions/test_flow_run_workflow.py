"""Run Workflow (spec US5)."""

import pytest

from bazzite_scheduler.actions.flow import RUN_WORKFLOW
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call, run_check
from tests.unit.builders import make_workflow

TEXT = ItemList.of(Kind.TEXT, ["a", "b"])


def test_all_at_once_calls_the_workflow_once(ctx: FakeRunContext) -> None:
    calls: list[tuple[str, ItemList]] = []

    def nested(workflow_id: str, items: ItemList) -> ItemList:
        calls.append((workflow_id, items))
        return ItemList.of(Kind.TEXT, ["r"])

    ctx.nested = nested
    assert call(RUN_WORKFLOW, ctx, TEXT, workflow="child") == ItemList.of(
        Kind.TEXT, ["r"]
    )
    assert calls == [("child", TEXT)]


def test_each_calls_per_item_and_joins_in_order(ctx: FakeRunContext) -> None:
    ctx.nested = lambda _, items: ItemList.of(Kind.TEXT, [items.values[0].upper(), "+"])
    result = call(RUN_WORKFLOW, ctx, TEXT, workflow="child", give_items="each")
    assert result == ItemList.of(Kind.TEXT, ["A", "+", "B", "+"])


def test_each_with_mixed_kinds_fails(ctx: FakeRunContext) -> None:
    results = iter([ItemList.of(Kind.TEXT, ["t"]), ItemList.of(Kind.FILE, ["/f"])])
    ctx.nested = lambda *_: next(results)
    with pytest.raises(
        ActionError, match=r"The workflow gave different kinds of items\."
    ):
        call(RUN_WORKFLOW, ctx, TEXT, workflow="child", give_items="each")


def test_output_input_keeps_the_input(ctx: FakeRunContext) -> None:
    ctx.nested = lambda *_: ItemList.of(Kind.TEXT, ["ignored"])
    assert call(RUN_WORKFLOW, ctx, TEXT, workflow="child", output="input") == TEXT


@pytest.mark.parametrize(
    "message",
    [
        "This workflow calls itself.",
        "Workflows are nested more than 5 deep.",
        'The workflow "x" no longer exists.',
        "Review this workflow before running it.",
    ],
)
def test_errors_from_the_runner_pass_through(ctx: FakeRunContext, message: str) -> None:
    def refuse(*_: object) -> ItemList:
        raise ActionError(message)

    ctx.nested = refuse
    with pytest.raises(ActionError) as error:
        call(RUN_WORKFLOW, ctx, workflow="child")
    assert str(error.value) == message


def test_the_check_blocks_the_workflows_own_id() -> None:
    from bazzite_scheduler.engine.contract import CheckInput

    workflow = make_workflow()
    assert RUN_WORKFLOW.check is not None
    [problem] = RUN_WORKFLOW.check(CheckInput({"workflow": workflow.id}, workflow, 0))
    assert problem.blocks_run and "calls itself" in problem.message
    assert run_check(RUN_WORKFLOW, workflow="someone-else") == []
