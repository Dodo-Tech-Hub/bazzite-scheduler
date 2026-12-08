"""Test helpers for the action library: a fake run context and hostile values."""

import threading
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.engine.contract import CheckInput, Problem
from bazzite_scheduler.engine.model import ItemList, LogLevel
from bazzite_scheduler.engine.questions import Answer, Question
from bazzite_scheduler.engine.variables import VariableValue
from bazzite_scheduler.host.bridge import HostResult

HOSTILE_VALUES = [
    "; rm -rf ~",
    "$(touch /tmp/pwned)",
    "`touch /tmp/pwned`",
    "it's",
    'say "hi"',
    "line one\nline two",
    "-leading-dash",
    "--flag=value",
    "with spaces and *.glob",
    "",
]


@dataclass
class HostCall:
    program: str
    args: tuple[str, ...]
    env: Mapping[str, str]
    cwd: Path | None
    stdin: str | None
    timeout: float | None
    in_app: bool


@dataclass
class FakeRunContext:
    """What an action's `run` receives, with everything recorded."""

    run_id: str = "run-1"
    workflow_id: str = "workflow-1"
    workflow_name: str = "Test workflow"
    action_index: int = 0
    pass_number: int = 1
    run_input: ItemList = field(default_factory=ItemList.empty)
    working_dir: Path = field(default_factory=Path.home)
    can_ask: bool = False
    desktop_available: bool = True
    stop: threading.Event = field(default_factory=threading.Event)
    logs: list[tuple[LogLevel, str]] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    host_calls: list[HostCall] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)
    variables: dict[str, VariableValue] = field(default_factory=dict)
    questions: list[Question] = field(default_factory=list)
    answers: list[Answer | Exception] = field(default_factory=list)
    host_handler: Callable[[HostCall], HostResult] | None = None
    nested: Callable[[str, ItemList], ItemList] | None = None
    on_stop_poll: Callable[[], None] | None = None

    def stop_requested(self) -> bool:
        if self.on_stop_poll is not None:
            self.on_stop_poll()
        return self.stop.is_set()

    def log(self, message: str, level: LogLevel = LogLevel.INFO) -> None:
        self.logs.append((level, message))

    def log_group(self, title: str) -> AbstractContextManager[None]:
        @contextmanager
        def group() -> Any:
            self.groups.append(title)
            yield

        return group()

    def mark_secret(self, value: str) -> None:
        self.secrets.append(value)

    def get_variable(self, name: str) -> VariableValue:
        return self.variables[name]

    def set_variable(self, name: str, value: str | ItemList) -> None:
        if isinstance(value, ItemList):
            self.variables[name] = VariableValue("\n".join(value.values), value)
        else:
            self.variables[name] = VariableValue(value)

    def script_env(self) -> dict[str, str]:
        return {f"BS_VAR_{n}": v.text for n, v in self.variables.items()}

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
    ) -> HostResult:
        call = HostCall(
            program, tuple(args), dict(env or {}), cwd, stdin, timeout, in_app
        )
        self.host_calls.append(call)
        if self.host_handler is not None:
            return self.host_handler(call)
        return HostResult(0, "", "")

    def ask(self, question: Question) -> Answer:
        self.questions.append(question)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def run_workflow(self, workflow_id: str, items: ItemList) -> ItemList:
        assert self.nested is not None
        return self.nested(workflow_id, items)

    def messages(self, level: LogLevel | None = None) -> list[str]:
        return [m for lv, m in self.logs if level is None or lv is level]


@pytest.fixture
def ctx(tmp_path: Path) -> FakeRunContext:
    return FakeRunContext(working_dir=tmp_path)


def call(
    definition: Any,
    ctx: FakeRunContext,
    given: ItemList | None = None,
    /,
    **settings: Any,
) -> ItemList:
    """Run one action with its defaults plus `settings`, the way the runner would."""
    values = {f.key: f.default for f in definition.settings} | settings
    return definition.run(given or ItemList.empty(), values, ctx)  # type: ignore[no-any-return]


@pytest.fixture
def work(tmp_path: Path) -> Path:
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


@pytest.fixture(autouse=True)
def trash_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOST_XDG_DATA_HOME", str(tmp_path / "hostdata"))
    return tmp_path / "hostdata" / "Trash"


def run_check(definition: Any, **settings: Any) -> list[Problem]:
    """The definition's check on one action with these settings, as the editor would call it."""
    from tests.unit.builders import make_workflow

    values = {f.key: f.default for f in definition.settings} | settings
    return list(definition.check(CheckInput(values, make_workflow(), 0)))
