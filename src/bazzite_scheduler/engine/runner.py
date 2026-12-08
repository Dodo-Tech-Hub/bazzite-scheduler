"""The sequential runner (FR-034, FR-035, FR-040, FR-041)."""

import os
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

from bazzite_scheduler.engine import events, kinds
from bazzite_scheduler.engine.checks import action_label, action_name
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    Settings,
)
from bazzite_scheduler.engine.events import EventSink, redact_event
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    Action,
    ActionLog,
    ActionOutcome,
    ItemList,
    Kind,
    LogEntry,
    LogLevel,
    Reason,
    RunResult,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.questions import Answer, Question
from bazzite_scheduler.engine.redact import Redactor
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.variables import (
    RunVariables,
    VariableValue,
    prepare_settings,
)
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
        self._run.redactor.add(value)

    def get_variable(self, name: str) -> VariableValue:
        return self._run.vars.get(name)

    def set_variable(self, name: str, value: str | ItemList) -> None:
        self._run.vars.set(name, value)
        if self._run.vars.is_secret(name):
            self._run.redactor.add(self._run.vars.get(name).text)

    def script_env(self) -> dict[str, str]:
        return self._run.vars.script_env()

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
        vars: RunVariables,
        redactor: Redactor,
        home: Path,
    ) -> None:
        self.vars = vars
        self.redactor = redactor
        self.home = home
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
        self.sink.on_observer_error = lambda message: self.log(
            None, message, LogLevel.ERROR
        )

    def _emit(self, event: events.Event) -> None:
        self.sink.emit(redact_event(event, self.redactor))

    def log(
        self, index: int | None, message: str, level: LogLevel = LogLevel.INFO
    ) -> None:
        message = self.redactor.apply(message)
        moment = now()
        self.entries.append(LogEntry(moment, index, self.depth, level, message))
        self._emit(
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
        self._emit(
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
                self._emit(events.ActionSkipped(self.run_id, now(), index, name))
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
        raw = {f.key: f.default for f in definition.settings}
        raw.update(action.settings)
        values = prepare_settings(
            definition.settings,
            raw,
            self.vars.texts(),
            home=self.home,
            working_dir=self.working_dir,
        )
        for field in definition.settings:
            value = values.get(field.key)
            if field.secret and isinstance(value, str):
                self.redactor.add(value)
        return MappingProxyType(values)

    def _prepare_input(
        self, definition: ActionDefinition, action: Action, items: ItemList
    ) -> tuple[ItemList, tuple[Kind, Kind] | None, str | None]:
        """The items the action receives, the converter used, or why it cannot receive them."""
        if not definition.accepts or action.ignore_input:
            return ItemList.empty(), None, None
        if not items.values:
            return items, None, None
        resolution = kinds.resolve(items.kind, definition.accepts)
        match resolution.step:
            case kinds.Step.PASS:
                return items, None, None
            case kinds.Step.RELABEL:
                return kinds.relabel(items), None, None
            case kinds.Step.CONVERT:
                assert resolution.target is not None  # noqa: S101
                try:
                    converted = kinds.convert(
                        items, resolution.target, self.working_dir
                    )
                except kinds.ConversionError as error:
                    return items, None, str(error)
                return converted, (items.kind, resolution.target), None
            case _:
                wanted = " or ".join(sorted(k.value for k in definition.accepts))
                return (
                    items,
                    None,
                    (
                        f"The items are {items.kind.value}, but this action accepts only {wanted}."
                    ),
                )

    @staticmethod
    def _wrong_kind(definition: ActionDefinition, output: ItemList) -> str | None:
        if not output.values or definition.provides is None:
            return None
        expected = definition.provides
        if output.kind is Kind.ANY or (
            expected is not Kind.ANY and output.kind is not expected
        ):
            return (
                f"The action returned the wrong kind of items "
                f"({output.kind.value} instead of {expected.value})."
            )
        return None

    def _run_action(
        self,
        index: int,
        action: Action,
        definition: ActionDefinition,
        name: str,
        items: ItemList,
    ) -> ItemList:
        received, conversion, message = self._prepare_input(definition, action, items)
        started = now()
        began = time.monotonic()
        self._emit(
            events.ActionStarted(
                self.run_id, started, index, action.id, name, len(received.values)
            )
        )
        if conversion is not None:
            self._emit(
                events.ConversionApplied(
                    self.run_id, now(), index, conversion[0], conversion[1]
                )
            )
            self.log(index, f"Converted {conversion[0].value} to {conversion[1].value}")
        output = ItemList.empty()
        if message is None:
            try:
                settings = self._settings(action, definition)
                returned = definition.run(received, settings, _Context(self, index))
                if not isinstance(returned, ItemList):
                    message = (
                        "The action returned something that is not a list of items."
                    )
                else:
                    message = self._wrong_kind(definition, returned)
                    if definition.provides is not None:
                        output = returned
            except ActionError as error:
                message = str(error)
            except Exception as error:
                self.log(
                    index, f"Internal error: {type(error).__name__}", LogLevel.ERROR
                )
                message = INTERNAL_ERROR
        ended = now()
        duration = round((time.monotonic() - began) * 1000)
        if message is not None:
            message = self.redactor.apply(message)
        base = replace(
            self.logs[index],
            started=started,
            ended=ended,
            duration_ms=duration,
            input_count=len(received.values),
            conversion=conversion,
        )
        if message is not None:
            self.logs[index] = replace(
                base, outcome=ActionOutcome.FAILED, message=message
            )
            self._emit(
                events.ActionFailed(self.run_id, ended, index, duration, message)
            )
            raise _ActionFailure(message)
        self.logs[index] = replace(
            base, outcome=ActionOutcome.SUCCEEDED, output_count=len(output.values)
        )
        self._emit(events.ActionFinished(self.run_id, ended, index, duration, output))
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
        overrides: Mapping[str, str] | None = None,
        home: Path | None = None,
        config_home: Path | None = None,
        redactor: Redactor | None = None,
    ) -> RunSummary:
        home = home or Path(os.environ.get("HOME") or Path.home())
        variables = RunVariables(
            workflow.variables,
            overrides or {},
            now(),
            home,
            config_home or home / ".config",
        )
        redactor = redactor or Redactor()
        for value in variables.secret_values():
            redactor.add(value)
        return _Run(
            self.registry,
            workflow,
            run_id,
            trigger,
            items,
            working_dir,
            sink,
            variables,
            redactor,
            home,
        ).execute()
