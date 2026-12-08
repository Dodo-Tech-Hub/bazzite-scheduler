"""Events the runner emits to observers (contracts/runner-events.md)."""

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from bazzite_scheduler.engine.contract import SettingField
from bazzite_scheduler.engine.model import (
    ItemList,
    Kind,
    LogLevel,
    Reason,
    RunResult,
    SettingValue,
    Trigger,
)
from bazzite_scheduler.engine.redact import Redactor


@dataclass(frozen=True)
class Event:
    run_id: str
    time: datetime


@dataclass(frozen=True)
class RunStarted(Event):
    workflow_id: str
    workflow_name: str
    trigger: Trigger
    action_count: int


@dataclass(frozen=True)
class ActionStarted(Event):
    index: int
    action_id: str
    name: str
    input_count: int


@dataclass(frozen=True)
class ConversionApplied(Event):
    index: int
    from_kind: Kind
    to_kind: Kind


@dataclass(frozen=True)
class LogEntry(Event):
    index: int | None
    depth: int
    level: LogLevel
    message: str


@dataclass(frozen=True)
class ActionFinished(Event):
    index: int
    duration_ms: int
    output: ItemList


@dataclass(frozen=True)
class ActionSkipped(Event):
    index: int
    name: str


@dataclass(frozen=True)
class ActionFailed(Event):
    index: int
    duration_ms: int
    message: str


@dataclass(frozen=True)
class Paused(Event):
    next_index: int


@dataclass(frozen=True)
class Resumed(Event):
    next_index: int


@dataclass(frozen=True)
class ShowWhenRun(Event):
    index: int
    settings: Mapping[str, SettingValue]
    fields: tuple[SettingField, ...]


@dataclass(frozen=True)
class RunFinished(Event):
    result: RunResult
    reason: Reason | None
    message: str | None
    ended: datetime
    output: ItemList | None


def redact_event(event: Event, redactor: Redactor) -> Event:
    """Mask secrets in the text of an event; the final output stays as it is (FR-032)."""
    match event:
        case LogEntry() | ActionFailed():
            return replace(event, message=redactor.apply(event.message))
        case ActionFinished():
            return replace(event, output=redactor.apply_items(event.output))
        case RunFinished():
            message = redactor.apply(event.message) if event.message else event.message
            return replace(event, message=message)
        case ShowWhenRun():
            hidden = {
                k: redactor.apply(v) if isinstance(v, str) else v
                for k, v in event.settings.items()
            }
            return replace(event, settings=hidden)
        case _:
            return event


class EventSink:
    """Sends events to observers in order; an observer that raises is removed (FR-040)."""

    def __init__(self, observers: Iterable[Callable[[Event], None]] = ()) -> None:
        self._observers = list(observers)
        self.on_observer_error: Callable[[str], None] | None = None

    def add(self, observer: Callable[[Event], None]) -> None:
        self._observers.append(observer)

    def emit(self, event: Event) -> None:
        for observer in list(self._observers):
            try:
                observer(event)
            except Exception as error:
                self._observers.remove(observer)
                logging.getLogger(__name__).warning("Observer failed: %r", error)
                if self.on_observer_error:
                    self.on_observer_error(
                        f"An observer failed and was removed: {type(error).__name__}."
                    )
