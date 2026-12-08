"""The sequential runner (FR-034, FR-035, FR-040, FR-041)."""

import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.checks import action_label, action_name
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    Settings,
)
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    Action,
    ActionLog,
    ActionOutcome,
    ItemList,
    LogEntry,
    LogLevel,
    Reason,
    RunResult,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.questions import Answer, Question
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.variables import VariableValue
from bazzite_scheduler.host.bridge import HostResult

INTERNAL_ERROR = "The action stopped because of an internal error."


def now() -> datetime:
    """Local time with millisecond precision, the precision stored in files."""
    moment = datetime.now().astimezone()
    return moment.replace(microsecond=moment.microsecond // 1000 * 1000)


@dataclass(frozen=True)
class RunSummary:
    result: RunResult
    reason: Reason | None
    message: str | None
    output: ItemList | None
    actions: tuple[ActionLog, ...]
    log: tuple[LogEntry, ...]
    ended: datetime


class _ActionFailure(Exception):  # noqa: N818
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class _Context:
    """What an action's `run` receives (contracts/action-definition.md, RunContext)."""

    def __init__(self, run: _Run, index: int) -> None:
        self._run = run
        self.run_id = run.run_id
        self.workflow_id = run.workflow.id
        self.workflow_name = run.workflow.name
        self.action_index = index
        self.pass_number = 1
        self.run_input = run.input
        self.working_dir = run.working_dir
        self.can_ask = False
        self.desktop_available = False

    def stop_requested(self) -> bool:
        return False

    def log(self, message: str, level: LogLevel = LogLevel.INFO) -> None:
        self._run.log(self.action_index, message, level)

    def log_group(self, title: str) -> AbstractContextManager[None]:
        return self._run.log_group(self.action_index, title)

    def mark_secret(self, value: str) -> None:
        raise NotImplementedError

    def get_variable(self, name: str) -> VariableValue:
        raise NotImplementedError

    def set_variable(self, name: str, value: str | ItemList) -> None:
        raise NotImplementedError

    def script_env(self) -> dict[str, str]:
        raise NotImplementedError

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
        raise NotImplementedError

    def ask(self, question: Question) -> Answer:
        raise NotImplementedError

    def run_workflow(self, workflow_id: str, items: ItemList) -> ItemList:
        raise NotImplementedError


class _Run:
    def __init__(
        self,
        registry: Registry,
        workflow: Workflow,
        run_id: str,
        trigger: Trigger,
        items: ItemList,
        working_dir: Path,
        sink: EventSink,
    ) -> None:
        self.registry = registry
        self.workflow = workflow
        self.run_id = run_id
        self.trigger = trigger
        self.input = items
        self.working_dir = working_dir
        self.sink = sink
        self.depth = 0
        self.entries: list[LogEntry] = []
        self.logs: list[ActionLog] = []
        sink.on_observer_error = lambda message: self.log(None, message, LogLevel.ERROR)

    def log(
        self, index: int | None, message: str, level: LogLevel = LogLevel.INFO
    ) -> None:
        moment = now()
        self.entries.append(LogEntry(moment, index, self.depth, level, message))
        self.sink.emit(
            events.LogEntry(self.run_id, moment, index, self.depth, level, message)
        )

    @contextmanager
    def log_group(self, index: int, title: str) -> Iterator[None]:
        self.log(index, title)
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1

    def execute(self) -> RunSummary:
        workflow = self.workflow
        self.sink.emit(
            events.RunStarted(
                self.run_id,
                now(),
                workflow.id,
                workflow.name,
                self.trigger,
                len(workflow.actions),
            )
        )
        self.logs = [self._not_run(i, a) for i, a in enumerate(workflow.actions)]
        current = self.input
        for index, action in enumerate(workflow.actions):
            definition = self.registry.get(action.definition)
            if definition is None:  # the check before the run rules this out
                return self._summary(
                    RunResult.FAILED,
                    Reason.ACTION_FAILED,
                    f"{action_label(index, action, None)} is not available.",
                    None,
                )
            name = action_name(action, definition)
            if action.disabled:
                self.logs[index] = replace(
                    self.logs[index], outcome=ActionOutcome.SKIPPED
                )
                self.sink.emit(events.ActionSkipped(self.run_id, now(), index, name))
                continue
            try:
                current = self._run_action(index, action, definition, name, current)
            except _ActionFailure as failure:
                label = action_label(index, action, definition)
                return self._summary(
                    RunResult.FAILED,
                    Reason.ACTION_FAILED,
                    f"{label} failed: {failure.message}",
                    None,
                )
        return self._summary(RunResult.SUCCEEDED, None, None, current)

    def _not_run(self, index: int, action: Action) -> ActionLog:
        definition = self.registry.get(action.definition)
        return ActionLog(
            index=index,
            action_id=action.id,
            definition=action.definition,
            name=action_name(action, definition),
            outcome=ActionOutcome.NOT_RUN,
        )

    def _settings(self, action: Action, definition: ActionDefinition) -> Settings:
        values = {f.key: f.default for f in definition.settings}
        values.update(action.settings)
        return MappingProxyType(values)

    def _run_action(
        self,
        index: int,
        action: Action,
        definition: ActionDefinition,
        name: str,
        items: ItemList,
    ) -> ItemList:
        started = now()
        began = time.monotonic()
        self.sink.emit(
            events.ActionStarted(
                self.run_id, started, index, action.id, name, len(items.values)
            )
        )
        message: str | None = None
        output = ItemList.empty()
        try:
            returned = definition.run(
                items, self._settings(action, definition), _Context(self, index)
            )
            if not isinstance(returned, ItemList):
                message = "The action returned something that is not a list of items."
            else:
                output = (
                    returned if definition.provides is not None else ItemList.empty()
                )
        except ActionError as error:
            message = str(error)
        except Exception as error:
            self.log(index, f"Internal error: {type(error).__name__}", LogLevel.ERROR)
            message = INTERNAL_ERROR
        ended = now()
        duration = round((time.monotonic() - began) * 1000)
        if message is not None:
            self.logs[index] = replace(
                self.logs[index],
                outcome=ActionOutcome.FAILED,
                started=started,
                ended=ended,
                duration_ms=duration,
                input_count=len(items.values),
                message=message,
            )
            self.sink.emit(
                events.ActionFailed(self.run_id, ended, index, duration, message)
            )
            raise _ActionFailure(message)
        self.logs[index] = replace(
            self.logs[index],
            outcome=ActionOutcome.SUCCEEDED,
            started=started,
            ended=ended,
            duration_ms=duration,
            input_count=len(items.values),
            output_count=len(output.values),
        )
        self.sink.emit(
            events.ActionFinished(self.run_id, ended, index, duration, output)
        )
        return output

    def _summary(
        self,
        result: RunResult,
        reason: Reason | None,
        message: str | None,
        output: ItemList | None,
    ) -> RunSummary:
        return RunSummary(
            result,
            reason,
            message,
            output,
            tuple(self.logs),
            tuple(self.entries),
            now(),
        )


class Runner:
    def __init__(self, registry: Registry) -> None:
        self.registry = registry

    def run(
        self,
        workflow: Workflow,
        *,
        run_id: str,
        trigger: Trigger,
        items: ItemList = NO_ITEMS,
        working_dir: Path,
        sink: EventSink,
    ) -> RunSummary:
        return _Run(
            self.registry, workflow, run_id, trigger, items, working_dir, sink
        ).execute()
