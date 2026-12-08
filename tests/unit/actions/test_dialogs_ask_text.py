"""Ask for Text (spec US3)."""

import pytest

from bazzite_scheduler.actions.dialogs import ASK_TEXT
from bazzite_scheduler.engine.contract import CheckInput, StopRun
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.engine.questions import Answer, Question
from tests.unit.actions.conftest import FakeRunContext, call


def test_the_answer_is_one_text_item_and_input_is_ignored(ctx: FakeRunContext) -> None:
    ctx.can_ask = True
    ctx.answers.append(Answer(True, "blue"))
    result = call(
        ASK_TEXT,
        ctx,
        ItemList.of(Kind.TEXT, ["ignored"]),
        question="Colour?",
        default_answer="red",
    )
    assert result == ItemList.of(Kind.TEXT, ["blue"])
    assert ctx.questions == [
        Question("Test workflow", "Colour?", "text", "OK", "Cancel", "red", True, False)
    ]


def test_hidden_typing_marks_the_answer_secret(ctx: FakeRunContext) -> None:
    ctx.can_ask = True
    ctx.answers.append(Answer(True, "s3cr3t"))
    call(ASK_TEXT, ctx, question="Password?", hide_typing=True)
    assert ctx.secrets == ["s3cr3t"] and ctx.questions[0].hide_typing


def test_cancel_stops_the_run(ctx: FakeRunContext) -> None:
    ctx.can_ask = True
    ctx.answers.append(Answer(False))
    with pytest.raises(StopRun):
        call(ASK_TEXT, ctx, question="q")


def test_without_a_person_the_default_text_is_the_answer(ctx: FakeRunContext) -> None:
    assert call(ASK_TEXT, ctx, question="q", default_answer="fallback") == ItemList.of(
        Kind.TEXT, ["fallback"]
    )


@pytest.mark.parametrize(
    ("choice", "default", "require", "warns"),
    [
        ("use_default", "", True, True),
        ("use_default", "x", True, False),
        ("use_default", "", False, False),
        ("fail", "", True, False),
    ],
)
def test_the_check_warns_when_nobody_could_answer(
    choice: str, default: str, require: bool, warns: bool
) -> None:
    assert ASK_TEXT.check is not None
    settings = {
        "if_nobody_can_answer": choice,
        "default_answer": default,
        "require_answer": require,
    }
    problems = ASK_TEXT.check(CheckInput(settings, None, 0))  # type: ignore[arg-type]
    assert [p.message for p in problems] == (
        ["Nobody can answer this question when the workflow runs on its own."]
        if warns
        else []
    )
    assert all(not p.blocks_run for p in problems)
