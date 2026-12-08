"""The action contract: everything an action author needs (contracts/action-definition.md)."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from bazzite_scheduler.engine.model import (
    ItemList,
    Kind,
    LogLevel,
    SettingValue,
    Workflow,
)

if TYPE_CHECKING:
    from bazzite_scheduler.engine.questions import Answer, Question
    from bazzite_scheduler.engine.variables import VariableValue
    from bazzite_scheduler.host.bridge import HostResult

Settings = Mapping[str, SettingValue]


class FieldType(StrEnum):
    TEXT = "text"
    MULTILINE_TEXT = "multiline_text"
    TEXT_LIST = "text_list"
    SCRIPT = "script"
    COMMAND = "command"
    NUMBER = "number"
    SWITCH = "switch"
    CHOICE = "choice"
    FILE = "file"
    FOLDER = "folder"
    PATH_LIST = "path_list"
    VARIABLE = "variable"
    APP = "app"
    WORKFLOW = "workflow"
    FILE_RULES = "file_rules"


class TouchKind(StrEnum):
    COMMAND = "command"
    PATH = "path"
    APP = "app"
    ADDRESS = "address"
    WORKFLOW = "workflow"


class PathOperation(StrEnum):
    READ = "read"
    WRITE = "write"
    MOVE = "move"
    MOVE_TO_TRASH = "move_to_trash"
    DELETE_PERMANENTLY = "delete_permanently"


@dataclass(frozen=True)
class Option:
    value: str
    label: str


@dataclass(frozen=True)
class Touch:
    kind: TouchKind
    operation: PathOperation | None = None
    when: tuple[str, SettingValue, PathOperation] | None = None


@dataclass(frozen=True)
class SettingField:
    key: str
    label: str
    type: FieldType
    default: SettingValue
    required: bool = False
    help: str = ""
    secret: bool = False
    options: tuple[Option, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    unit: str = ""
    integer: bool = False
    touch: Touch | None = None
    shown_when: tuple[str, SettingValue] | None = None


@dataclass(frozen=True)
class Description:
    summary: str
    input: str = ""
    result: str = ""
    options: str = ""
    requires: str = ""
    note: str = ""


@dataclass(frozen=True)
class CheckInput:
    settings: Mapping[str, SettingValue]
    workflow: Workflow
    index: int


@dataclass(frozen=True)
class Problem:
    message: str
    blocks_run: bool = True


class ActionError(Exception):
    """An action failed; the message is plain language shown to the person."""


class StopRun(Exception):  # noqa: N818
    """Stop the run on purpose; the run ends `stopped` with this message."""


class RepeatRun(Exception):  # noqa: N818
    """Restart the run at the first action with these items (002 Loop)."""

    def __init__(self, items: ItemList) -> None:
        super().__init__("repeat")
        self.items = items


class RunContext(Protocol):
    run_id: str
    workflow_id: str
    workflow_name: str
    action_index: int
    pass_number: int
    run_input: ItemList
    working_dir: Path
    can_ask: bool
    desktop_available: bool

    def stop_requested(self) -> bool: ...

    def log(self, message: str, level: LogLevel = LogLevel.INFO) -> None: ...

    def log_group(self, title: str) -> AbstractContextManager[None]: ...

    def mark_secret(self, value: str) -> None: ...

    def get_variable(self, name: str) -> VariableValue: ...

    def set_variable(self, name: str, value: str | ItemList) -> None: ...

    def script_env(self) -> dict[str, str]: ...

    def run_host(
        self,
        program: str,
        args: Sequence[str] = (),
        *,
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        stdin: str | None = None,
        timeout: float | None = None,
        in_app: bool = False,
    ) -> HostResult: ...

    def ask(self, question: Question) -> Answer: ...

    def run_workflow(self, workflow_id: str, items: ItemList) -> ItemList: ...


UpgradeStep = Callable[[dict[str, SettingValue]], dict[str, SettingValue]]
RunFunction = Callable[[ItemList, Settings, RunContext], ItemList]


@dataclass(frozen=True)
class ActionDefinition:
    id: str
    version: int
    name: str
    category: str
    description: Description
    accepts: frozenset[Kind]
    provides: Kind | None
    settings: tuple[SettingField, ...]
    run: RunFunction
    keywords: tuple[str, ...] = ()
    input_optional: bool = False
    needs_person: bool = False
    needs_person_when: tuple[str, SettingValue] | None = None
    runs_on_host: bool = False
    can_show_when_run: bool = True
    input_touch: Touch | None = None
    upgrades: Mapping[int, UpgradeStep] = field(default_factory=dict)
    check: Callable[[CheckInput], Sequence[Problem]] | None = None
