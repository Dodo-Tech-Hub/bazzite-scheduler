"""Get ready to play (spec 002 US3 scenarios 1 to 4), with a scripted answerer and a fake host bridge."""

import json
import threading
from pathlib import Path

import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.launch import start_run
from bazzite_scheduler.engine.model import Reason, RunResult, Trigger
from bazzite_scheduler.engine.questions import Answer, Question
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import HostCommand, HostResult
from tests.integration.support import FIXTURES, install_data

BROWSER_UNIT = "app-gnome-org.test.Browser-77.scope"


class Scripted:
    def __init__(self, answer: Answer) -> None:
        self.answer = answer
        self.questions: list[Question] = []

    def ask(
        self, question: Question, *, stop: threading.Event, deadline: float | None
    ) -> Answer:
        self.questions.append(question)
        return self.answer


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> list[HostCommand]:
    seen: list[HostCommand] = []

    def fake(
        command: HostCommand, *, stop: object = None, deadline: object = None
    ) -> HostResult:
        seen.append(command)
        if "list-units" in command.args:
            return HostResult(0, json.dumps([{"unit": BROWSER_UNIT}]), "")
        if "is-active" in command.args:
            return HostResult(0, "inactive", "")
        return HostResult(0, "", "")

    monkeypatch.setattr(bridge, "run", fake)
    monkeypatch.setenv("DISPLAY", ":99")
    return seen


def run(answerer: Scripted, *, no_interaction: bool = False) -> object:
    data = json.loads((FIXTURES / "002" / "us3-game.json").read_text(encoding="utf-8"))
    workflow_id = install_data(data)
    return start_run(
        workflow_id,
        registry=load_registry(),
        trigger=Trigger.COMMAND_LINE,
        working_dir=Path.home(),
        answerer=answerer,
        no_interaction=no_interaction,
    )


def calls(host: list[HostCommand]) -> list[tuple[str, ...]]:
    return [(c.program, *c.args) for c in host]


def test_continue_quits_the_app_and_requests_the_steam_launch(
    host: list[HostCommand],
) -> None:
    answerer = Scripted(Answer(True))
    outcome = run(answerer)
    assert outcome.exit_code == 0  # type: ignore[attr-defined]
    assert answerer.questions[0].message.startswith("Close the browser")
    flat = calls(host)
    assert (
        "systemctl",
        "--user",
        "kill",
        "--signal=SIGTERM",
        "--",
        BROWSER_UNIT,
    ) in flat
    assert any("steam://rungameid/1245620" in call for call in flat)


def test_cancel_stops_the_run_with_nothing_quit_or_launched(
    host: list[HostCommand],
) -> None:
    outcome = run(Scripted(Answer(False)))
    assert outcome.exit_code == 4  # type: ignore[attr-defined]
    assert outcome.record.result is RunResult.STOPPED  # type: ignore[attr-defined]
    assert host == []


def test_no_interaction_fails_with_nobody_can_answer_and_quits_nothing(
    host: list[HostCommand],
) -> None:
    answerer = Scripted(Answer(True))
    outcome = run(answerer, no_interaction=True)
    assert outcome.exit_code == 1  # type: ignore[attr-defined]
    assert outcome.record.reason is Reason.NOBODY_CAN_ANSWER  # type: ignore[attr-defined]
    assert host == [] and answerer.questions == []
