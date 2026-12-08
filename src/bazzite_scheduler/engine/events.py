"""Events the runner emits to observers (contracts/runner-events.md)."""

from collections.abc import Mapping
from dataclasses import dataclass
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
