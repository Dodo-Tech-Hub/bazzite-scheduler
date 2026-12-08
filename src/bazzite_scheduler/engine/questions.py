"""Question and answer types for actions that need a person, and the answerer that shows them.

The question travels as JSON to the app's hidden `ask` command and the answer comes back as JSON (research A9).
Neither JSON is ever logged: a hidden answer is passed to `ctx.mark_secret` by the action before it leaves.
"""

import json
import sys
import threading
from dataclasses import asdict, dataclass
from typing import Any, Literal, Protocol

from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.host import bridge

QuestionKind = Literal["confirm", "text"]
NO_DISPLAY = "The question could not be shown on the desktop."


@dataclass(frozen=True)
class Question:
    title: str = ""
    message: str = ""
    kind: QuestionKind = "confirm"
    continue_label: str = "Continue"
    stop_label: str = "Cancel"
    default_text: str = ""
    require_answer: bool = False
    hide_typing: bool = False

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, data: Any) -> Question:
        """Build a Question from the JSON of the hidden command; ValueError when it is not valid."""
        if not isinstance(data, dict):
            raise ValueError("The question must be a JSON object.")
        defaults = asdict(cls())
        extra = set(data) - set(defaults)
        if extra:
            raise ValueError(f'Unknown field "{sorted(extra)[0]}".')
        merged = {**defaults, **data}
        for key, default in defaults.items():
            if type(merged[key]) is not type(default):
                raise ValueError(f'"{key}" has the wrong type.')
        if merged["kind"] not in ("confirm", "text"):
            raise ValueError('"kind" must be "confirm" or "text".')
        return cls(**merged)


@dataclass(frozen=True)
class Answer:
    proceed: bool = True
    text: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str) -> Answer:
        try:
            data = json.loads(text)
        except ValueError as error:
            raise ActionError(NO_DISPLAY) from error
        if (
            not isinstance(data, dict)
            or set(data) - {"proceed", "text"}
            or not isinstance(data.get("proceed"), bool)
            or not isinstance(data.get("text", ""), str)
        ):
            raise ActionError(NO_DISPLAY)
        return cls(data["proceed"], data.get("text", ""))


class Answerer(Protocol):
    def ask(
        self, question: Question, *, stop: threading.Event, deadline: float | None
    ) -> Answer:
        """Block until answered, stopped, or past `deadline` (a monotonic time)."""
        ...


class DialogAnswerer:
    """Shows the question with the app's hidden `ask` command, inside the app (research A9)."""

    def ask(
        self, question: Question, *, stop: threading.Event, deadline: float | None
    ) -> Answer:
        command = bridge.HostCommand(
            sys.executable,
            ("-m", "bazzite_scheduler", "ask"),
            stdin=question.to_json(),
            in_app=True,
        )
        try:
            result = bridge.run(command, stop=stop, deadline=deadline)
        except bridge.HostError as error:
            raise ActionError(NO_DISPLAY) from error
        if result.exit_status != 0:
            raise ActionError(NO_DISPLAY)
        return Answer.from_json(result.stdout)
