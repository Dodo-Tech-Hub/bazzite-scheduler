"""Trigger plug-in points: start hooks, start decisions, and per-type rules (research R20)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from bazzite_scheduler.engine.checks import Issue
from bazzite_scheduler.engine.events import Event
from bazzite_scheduler.engine.model import ItemList, Workflow

if TYPE_CHECKING:
    from bazzite_scheduler.engine.launch import RunOutcome


class Go(StrEnum):
    RUN = "run"
    WAIT_AND_RUN = "wait_and_run"


RUN = Go.RUN
WAIT_AND_RUN = Go.WAIT_AND_RUN


@dataclass(frozen=True)
class RunWith:
    """Run with these input items (and `event_*` built-ins, 007) instead of the caller's."""

    items: ItemList
    variables: Mapping[str, str] = field(default_factory=dict)
    wait: bool = False
    event: str | None = None


@dataclass(frozen=True)
class Skip:
    reason: str
    message: str
    event: str | None = None


@dataclass(frozen=True)
class Fail:
    reason: str
    message: str
    event: str | None = None


@dataclass(frozen=True)
class Quiet:
    message: str


StartDecision = Go | RunWith | Skip | Fail | Quiet


class TriggerHooks(Protocol):
    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision: ...

    def on_event(self, event: Event) -> None: ...

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool: ...


@dataclass(frozen=True)
class TypeRules:
    """What a workflow type adds: extra checks, and the trigger line of the review summary."""

    check: Callable[[Workflow, datetime], list[Issue]]
    review_line: Callable[[Workflow], str]
