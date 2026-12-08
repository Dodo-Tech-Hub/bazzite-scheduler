"""Ask for Confirmation (spec US3)."""

import pytest

from bazzite_scheduler.actions.dialogs import CONFIRM
from bazzite_scheduler.engine.contract import StopRun
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.engine.questions import Answer, Question
from tests.unit.actions.conftest import FakeRunContext, call

GIVEN = ItemList.of(Kind.TEXT, ["x"])


def test_continue_passes_the_input_on(ctx: FakeRunContext) -> None:
    ctx.can_ask = True
    ctx.answers.append(Answer(True))
    assert call(CONFIRM, ctx, GIVEN, message="Sure?") == GIVEN
    assert ctx.questions == [
        Question("Test workflow", "Sure?", "confirm", "Continue", "Cancel")
    ]


def test_cancel_or_a_closed_window_stops_the_run(ctx: FakeRunContext) -> None:
    ctx.can_ask = True
    ctx.answers.append(Answer(False))
    with pytest.raises(StopRun, match="Not now was chosen"):
        call(CONFIRM, ctx, GIVEN, message="m", stop_label="Not now")


@pytest.mark.parametrize(("default", "goes_on"), [("continue", True), ("stop", False)])
def test_without_a_person_the_default_answer_decides(
    ctx: FakeRunContext, default: str, goes_on: bool
) -> None:
    ctx.can_ask = False
    if goes_on:
        assert call(CONFIRM, ctx, GIVEN, message="m", default_answer=default) == GIVEN
    else:
        with pytest.raises(StopRun):
            call(CONFIRM, ctx, GIVEN, message="m", default_answer=default)
    assert not ctx.questions


def test_the_default_answer_is_shown_only_for_use_default() -> None:
    field = next(f for f in CONFIRM.settings if f.key == "default_answer")
    assert field.shown_when == ("if_nobody_can_answer", "use_default")


def test_it_needs_a_person_and_opts_out_of_show_when_run() -> None:
    assert CONFIRM.needs_person and not CONFIRM.can_show_when_run
