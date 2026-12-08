"""Question and answer types for people-needing actions.

ponytail: placeholders so the action contract can name them, 002 completes the fields and adds DialogAnswerer.
"""

import threading
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Question:
    title: str = ""
    message: str = ""


@dataclass(frozen=True)
class Answer:
    value: str = ""


class Answerer(Protocol):
    def ask(
        self, question: Question, *, stop: threading.Event, deadline: float | None
    ) -> Answer:
        """Block until answered, stopped, or past `deadline` (a monotonic time)."""
        ...
