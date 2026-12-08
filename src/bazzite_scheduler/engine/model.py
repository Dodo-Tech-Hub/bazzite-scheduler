"""Immutable model: workflows, actions, variables, item lists, and run records."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any


class Kind(StrEnum):
    TEXT = "text"
    FILE = "file"
    URL = "url"
    ANY = "any"


class WorkflowType(StrEnum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"
    EVENT = "event"
    FOLDER_ACTION = "folder_action"
    QUICK_ACTION = "quick_action"
    APPLICATION = "application"


class Trust(StrEnum):
    TRUSTED = "trusted"
    UNTRUSTED = "untrusted"


class Trigger(StrEnum):
    EDITOR = "Editor"
    COMMAND_LINE = "Command line"
    SCHEDULE = "Schedule"
    EVENT = "Event"
    FOLDER_CHANGE = "Folder change"
    QUICK_ACTION_DOLPHIN = "Quick Action (Dolphin)"
    QUICK_ACTION_FILES = "Quick Action (Files)"
    APPLICATION = "Application"


class RunResult(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    STOPPED = "stopped"
    SKIPPED = "skipped"


class Reason(StrEnum):
    ACTION_FAILED = "action_failed"
    TIMED_OUT = "timed_out"
    NOT_VALID = "not_valid"
    NOBODY_CAN_ANSWER = "nobody_can_answer"
    NEEDS_REVIEW = "needs_review"
    CANNOT_LOAD = "cannot_load"
    INTERRUPTED = "interrupted"
    NOTHING_SELECTED = "nothing_selected"
    INPUT_NOT_ACCEPTED = "input_not_accepted"
    ALREADY_RUNNING = "already_running"
    CONDITIONS_NOT_MET = "conditions_not_met"
    SKIPPED_BY_YOU = "skipped_by_you"
    NO_ANSWER = "no_answer"
    LOOP_GUARD = "loop_guard"


class ActionOutcome(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    NOT_RUN = "not_run"


class LogLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z"
)


def is_uuid(text: str) -> bool:
    """True for a lowercase UUID v4, the only shape of workflow, action, and run ids."""
    return UUID_PATTERN.match(text) is not None


def format_time(moment: datetime) -> str:
    """ISO 8601 with milliseconds and offset, as stored in files (research R16)."""
    return moment.isoformat(timespec="milliseconds")


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text)


@dataclass(frozen=True)
class ItemList:
    """Items passed between actions: one kind per list (FR-022)."""

    kind: Kind
    values: tuple[str, ...] = ()

    @staticmethod
    def of(kind: Kind, values: Iterable[str]) -> ItemList:
        return ItemList(kind, tuple(values))

    @staticmethod
    def empty() -> ItemList:
        return ItemList(Kind.ANY, ())


NO_ITEMS = ItemList.empty()


@dataclass(frozen=True)
class Variable:
    name: str
    value: str = ""
    secret: bool = False


SettingValue = str | int | float | bool | list[str]


@dataclass(frozen=True)
class Action:
    id: str
    definition: str
    settings: Mapping[str, SettingValue] = field(default_factory=dict)
    definition_version: int = 1
    title: str | None = None
    ignore_input: bool = False
    disabled: bool = False
    show_when_run: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "settings", MappingProxyType(dict(self.settings)))


@dataclass(frozen=True)
class TriggerSettings:
    """The `trigger` object. `None` means the field is absent from the file.

    `extra` keeps the keys other features own (`conditions`, `ask_before_running`,
    `notify_when_run`, `event`) as raw JSON so a save never drops them.
    """

    # ponytail: 007 fields are raw JSON, give them types when 007 is built.
    enabled: bool | None = None
    notify_on_failure: bool | None = None
    schedule: Mapping[str, Any] | None = None
    folder: Mapping[str, Any] | None = None
    desktop: Mapping[str, Any] | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Workflow:
    id: str
    name: str
    schema_version: int = 1
    type: WorkflowType = WorkflowType.MANUAL
    timeout_seconds: int = 3600
    trust: Trust = Trust.TRUSTED
    variables: tuple[Variable, ...] = ()
    actions: tuple[Action, ...] = ()
    trigger: TriggerSettings = field(default_factory=TriggerSettings)
    created: str = ""
    modified: str = ""
    # In memory only, never written.
    loaded_from_version: int | None = None
    source_path: Path | None = None
    in_store: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "variables", tuple(self.variables))
        object.__setattr__(self, "actions", tuple(self.actions))


@dataclass(frozen=True)
class ActionLog:
    index: int
    action_id: str
    definition: str
    name: str
    outcome: ActionOutcome
    started: datetime | None = None
    ended: datetime | None = None
    duration_ms: int | None = None
    input_count: int | None = None
    output_count: int | None = None
    conversion: tuple[Kind, Kind] | None = None
    message: str | None = None


@dataclass(frozen=True)
class LogEntry:
    time: datetime
    action_index: int | None
    depth: int
    level: LogLevel
    message: str


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    workflow_id: str
    workflow_name: str
    trigger: Trigger
    started: datetime
    ended: datetime | None
    result: RunResult | None
    reason: Reason | None
    message: str | None
    timeout_seconds: int
    input: ItemList
    actions: tuple[ActionLog, ...] = ()
    log: tuple[LogEntry, ...] = ()
    event: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "actions", tuple(self.actions))
        object.__setattr__(self, "log", tuple(self.log))
