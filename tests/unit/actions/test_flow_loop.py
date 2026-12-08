"""Loop (spec US5)."""

import pytest

from bazzite_scheduler.actions.flow import LOOP
from bazzite_scheduler.engine.contract import RepeatRun
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.engine.questions import Answer, Question
from tests.unit.actions.conftest import FakeRunContext, call, run_check
from tests.unit.builders import make_action, make_workflow

CURRENT = ItemList.of(Kind.TEXT, ["now"])
ORIGINAL = ItemList.of(Kind.TEXT, ["first"])


def test_times_repeats_while_the_pass_is_below_times(ctx: FakeRunContext) -> None:
    ctx.pass_number = 1
    with pytest.raises(RepeatRun) as repeat:
        call(LOOP, ctx, CURRENT, times=3)
    assert repeat.value.items == CURRENT
    ctx.pass_number = 3
    assert call(LOOP, ctx, CURRENT, times=3) == CURRENT


def test_original_input_is_used_when_asked(ctx: FakeRunContext) -> None:
    ctx.run_input = ORIGINAL
    with pytest.raises(RepeatRun) as repeat:
        call(LOOP, ctx, CURRENT, times=2, next_input="original")
    assert repeat.value.items == ORIGINAL


@pytest.mark.parametrize("times", [0, -4])
def test_times_below_one_runs_once(ctx: FakeRunContext, times: int) -> None:
    assert call(LOOP, ctx, CURRENT, times=times) == CURRENT


def test_ask_mode_asks_and_repeats_on_continue(ctx: FakeRunContext) -> None:
    ctx.can_ask = True
    ctx.answers.append(Answer(True))
    with pytest.raises(RepeatRun):
        call(LOOP, ctx, CURRENT, repeat="ask")
    [question] = ctx.questions
    assert question == Question(
        "Test workflow", "Run the actions above again?", "confirm", "Continue", "Stop"
    )


def test_the_stop_answer_passes_the_input_on(ctx: FakeRunContext) -> None:
    ctx.can_ask = True
    ctx.answers.append(Answer(False))
    assert call(LOOP, ctx, CURRENT, repeat="ask") == CURRENT


@pytest.mark.parametrize(("default", "repeats"), [("continue", True), ("stop", False)])
def test_without_a_person_the_default_answer_decides(
    ctx: FakeRunContext, default: str, repeats: bool
) -> None:
    if repeats:
        with pytest.raises(RepeatRun):
            call(LOOP, ctx, CURRENT, repeat="ask", default_answer=default)
    else:
        assert call(LOOP, ctx, CURRENT, repeat="ask", default_answer=default) == CURRENT
    assert not ctx.questions


def test_a_person_is_needed_only_in_ask_mode() -> None:
    assert LOOP.needs_person_when == ("repeat", "ask") and not LOOP.needs_person


def test_the_check_warns_about_times_below_one() -> None:
    [problem] = run_check(LOOP, times=0)
    assert problem.message == "Times is less than 1, so the actions run once."
    assert not problem.blocks_run
    assert run_check(LOOP, times=2) == []


def test_a_second_loop_is_a_blocking_problem() -> None:
    from bazzite_scheduler.engine.contract import CheckInput

    workflow = make_workflow(
        actions=[make_action("flow.loop"), make_action("flow.loop")]
    )
    values = {f.key: f.default for f in LOOP.settings}
    assert LOOP.check is not None
    assert LOOP.check(CheckInput(values, workflow, 0)) == []
    [problem] = LOOP.check(CheckInput(values, workflow, 1))
    assert problem.blocks_run


def test_fields_are_shown_by_repeat() -> None:
    shown = {f.key: f.shown_when for f in LOOP.settings}
    assert shown["times"] == ("repeat", "times") and shown["default_answer"] == (
        "repeat",
        "ask",
    )
