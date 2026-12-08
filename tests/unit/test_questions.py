"""Question and Answer JSON, and DialogAnswerer (spec 002 US3)."""

import json
import sys
import threading

import pytest

from bazzite_scheduler.engine import questions
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.questions import Answer, DialogAnswerer, Question
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import HostCommand, HostResult


def test_a_question_round_trips() -> None:
    question = Question("T", "M", "text", "OK", "No", "d", True, True)
    assert Question.from_dict(json.loads(question.to_json())) == question


def test_missing_fields_take_their_defaults() -> None:
    assert Question.from_dict({"title": "T"}) == Question(title="T")


@pytest.mark.parametrize(
    "data",
    [[], {"title": 1}, {"nope": "x"}, {"kind": "poll"}, {"require_answer": "yes"}],
)
def test_bad_questions_raise_value_error(data: object) -> None:
    with pytest.raises(ValueError):
        Question.from_dict(data)


def test_an_answer_round_trips_and_bad_ones_fail() -> None:
    assert Answer.from_json(Answer(False, "x").to_json()) == Answer(False, "x")
    for bad in ("", "[]", '{"proceed": "yes"}', '{"proceed": true, "extra": 1}'):
        with pytest.raises(ActionError):
            Answer.from_json(bad)


def test_dialog_answerer_runs_the_ask_command_in_the_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def fake(
        command: HostCommand,
        *,
        stop: threading.Event | None = None,
        deadline: float | None = None,
    ) -> HostResult:
        seen.update(command=command, stop=stop, deadline=deadline)
        return HostResult(0, '{"proceed": true, "text": "blue"}\n', "")

    monkeypatch.setattr(bridge, "run", fake)
    stop = threading.Event()
    question = Question("T", "M", "text")
    assert DialogAnswerer().ask(question, stop=stop, deadline=5.0) == Answer(
        True, "blue"
    )
    command = seen["command"]
    assert isinstance(command, HostCommand)
    assert command.program == sys.executable
    assert tuple(command.args) == ("-m", "bazzite_scheduler", "ask")
    assert command.in_app and command.stdin == question.to_json()
    assert seen["stop"] is stop and seen["deadline"] == 5.0


@pytest.mark.parametrize("result", [HostResult(3, "", ""), HostResult(2, "", "bad")])
def test_a_failed_dialog_is_one_plain_error(
    monkeypatch: pytest.MonkeyPatch, result: HostResult
) -> None:
    monkeypatch.setattr(bridge, "run", lambda *_, **__: result)
    with pytest.raises(ActionError, match="could not be shown on the desktop"):
        DialogAnswerer().ask(Question(), stop=threading.Event(), deadline=None)


def test_the_module_is_importable_without_gi() -> None:
    assert questions.NO_DISPLAY.endswith("desktop.")
