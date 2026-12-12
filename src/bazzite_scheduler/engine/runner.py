"""The sequential runner (FR-034, FR-035, FR-040, FR-041)."""

import os
import shlex
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType

from bazzite_scheduler.engine import events, kinds
from bazzite_scheduler.engine.checks import action_label, action_name
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    FieldType,
    RepeatRun,
    Settings,
    StopRun,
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
    SettingValue,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.questions import Answer, Answerer, Question
from bazzite_scheduler.engine.redact import Redactor
from bazzite_scheduler.engine.registry import IF_NOBODY_CAN_ANSWER, Registry
from bazzite_scheduler.engine.variables import (
    RunVariables,
    VariableValue,
    prepare_settings,
)
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import (
    HostCommand,
    HostResult,
    HostStopped,
    HostTimeout,
)

EXTERNAL_POLL = 0.25
INTERNAL_ERROR = "The action stopped because of an internal error."
MAX_NESTING = 5
HIDDEN = "[hidden]"

WorkflowLoader = Callable[[str], Workflow]
"""Returns a stored workflow ready to run; raises `ActionError` when it is missing, untrusted, or not valid."""


def desktop_available(env: Mapping[str, str] | None = None) -> bool:
    """Can a window open here? A Wayland socket or an X display (research R14)."""
    env = os.environ if env is None else env
    display, runtime = env.get("WAYLAND_DISPLAY"), env.get("XDG_RUNTIME_DIR")
    if display and runtime and Path(runtime, display).exists():
        return True
    return bool(env.get("DISPLAY"))


def describe_duration(seconds: int) -> str:
    for unit, size in (("hour", 3600), ("minute", 60)):
        if seconds >= size and seconds % size == 0:
            count = seconds // size
            return f"{count} {unit}{'s' if count != 1 else ''}"
    return f"{seconds} second{'s' if seconds != 1 else ''}"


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


class RunState(StrEnum):
    CHECKING = "checking"
    RUNNING = "running"
    PAUSED = "paused"
    WAITING_FOR_ANSWER = "waiting_for_answer"
    STOPPING = "stopping"
    FINISHED = "finished"


@dataclass(frozen=True)
class ShowAnswer:
    """The observer's answer to `ShowWhenRun`: continue with values for this run, or cancel."""

    settings: Mapping[str, SettingValue] | None

    @classmethod
    def continue_with(cls, settings: Mapping[str, SettingValue]) -> ShowAnswer:
        return cls(dict(settings))

    @classmethod
    def cancel(cls) -> ShowAnswer:
        return cls(None)


class RunControl:
    """Pause, step, resume, and stop a run from any thread (contracts/runner-events.md)."""

    def __init__(self) -> None:
        self.cond = threading.Condition(threading.RLock())
        self.stop_event = threading.Event()
        self.pause_requested = False
        self.steps = 0
        self.answer: ShowAnswer | None = None
        self._state = RunState.CHECKING

    @property
    def state(self) -> RunState:
        return self._state

    def set_state(self, state: RunState) -> None:
        with self.cond:
            if self._state is not RunState.FINISHED and (
                state is RunState.FINISHED or not self.stop_event.is_set()
            ):
                self._state = state

    def pause(self) -> None:
        with self.cond:
            self.pause_requested = True

    def step(self) -> None:
        with self.cond:
            if self._state is RunState.PAUSED:
                self.steps = 1
                self.cond.notify_all()
            else:
                self.pause_requested = True

    def resume(self) -> None:
        with self.cond:
            self.pause_requested = False
            self.steps = 0
            self.cond.notify_all()

    def answer_show_when_run(self, answer: ShowAnswer) -> None:
        with self.cond:
            self.answer = answer
            self.cond.notify_all()

    def stop(self) -> None:
        with self.cond:
            self.stop_event.set()
            if self._state is not RunState.FINISHED:
                self._state = RunState.STOPPING
            self.cond.notify_all()


class _RunEnd(ActionError):  # noqa: N818
    """An action failure that ends the whole run with this result (stop or run timeout)."""

    def __init__(self, result: RunResult, reason: Reason | None, message: str) -> None:
        super().__init__(message)
        self.result = result
        self.reason = reason


class _ActionFailure(Exception):  # noqa: N818
    def __init__(
        self, message: str, *, reason: Reason | None = None, whole: bool = False
    ) -> None:
        super().__init__(message)
        self.message = message
        self.reason = reason
        self.whole = whole  # the message already says which action failed


class _Repeat(Exception):  # noqa: N818
    """An action asked for another pass (`RepeatRun`)."""

    def __init__(self, items: ItemList) -> None:
        super().__init__("repeat")
        self.items = items


class _Root[T]:
    """An attribute that lives on the root run, so a nested run shares it."""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = "_" + name

    def __get__(self, run: _Run, owner: type | None = None) -> T:
        value: T = getattr(run.root, self.name)
        return value

    def __set__(self, run: _Run, value: T) -> None:
        setattr(run.root, self.name, value)


class _Context:
    """What an action's `run` receives (contracts/action-definition.md, RunContext)."""

    def __init__(self, run: _Run, index: int) -> None:
        self._run = run
        self.run_id = run.run_id
        self.workflow_id = run.workflow.id
        self.workflow_name = run.workflow.name
        self.action_index = index
        self.pass_number = run.pass_number
        self.run_input = run.input
        self.working_dir = run.working_dir
        self.can_ask = run.action_can_ask
        self.desktop_available = run.desktop

    def stop_requested(self) -> bool:
        return self._run.stop.is_set()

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
        run = self._run
        try:
            command = HostCommand(
                program,
                tuple(args),
                dict(env or {}),
                cwd or run.working_dir,
                stdin,
                timeout,
                in_app,
            )
        except ValueError as error:
            raise ActionError(str(error)) from error
        where = "in app" if in_app else "on host"
        self.log(f"Running {where}: {shlex.join([program, *args])}")
        began = time.monotonic()
        try:
            result = bridge.run(command, stop=run.stop, deadline=run.deadline)
        except HostTimeout as error:
            if error.by_deadline:
                raise _RunEnd(
                    RunResult.FAILED, Reason.TIMED_OUT, run.timeout_message()
                ) from error
            raise ActionError(str(error)) from error
        except HostStopped as error:
            raise _RunEnd(RunResult.STOPPED, None, "The run was stopped.") from error
        except bridge.HostError as error:
            raise ActionError(str(error)) from error
        except FileNotFoundError as error:
            raise ActionError(str(error)) from error
        spent = round((time.monotonic() - began) * 1000)
        self.log(f"Finished with status {result.exit_status} in {spent} ms")
        return result

    def ask(self, question: Question) -> Answer:
        run = self._run
        if not self.can_ask or run.answerer is None:
            raise ActionError("Nobody can answer this question.")
        control = run.control
        began = time.monotonic()
        with control.cond:
            run.waiting += 1
            control.set_state(RunState.WAITING_FOR_ANSWER)
        try:
            # No deadline: the time spent waiting does not count toward the timeout (FR-037).
            return run.answerer.ask(question, stop=run.stop, deadline=None)
        finally:
            with control.cond:
                run.shift_deadline(time.monotonic() - began)
                run.waiting -= 1
                if not run.waiting:
                    control.set_state(RunState.RUNNING)
            if run.ending is not None:
                raise run.ending

    def run_workflow(self, workflow_id: str, items: ItemList) -> ItemList:
        return self._run.run_nested(self.action_index, workflow_id, items)


class _Run:
    ABANDON_AFTER = 10.0
    deadline = _Root[float | None]()
    ending = _Root[_RunEnd | None]()
    ending_at = _Root[float]()
    last_external = _Root[float]()
    waiting = _Root[int]()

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
        control: RunControl,
        external_stop: Callable[[], bool] | None,
        *,
        config_home: Path | None = None,
        answerer: Answerer | None = None,
        no_interaction: bool = False,
        loader: WorkflowLoader | None = None,
        parent: _Run | None = None,
        parent_index: int = 0,
        chain: tuple[str, ...] = (),
    ) -> None:
        self.parent = parent
        self.parent_index = parent_index
        self.root: _Run = parent.root if parent else self
        self.chain = (*chain, workflow.id)
        self.config_home = config_home or home / ".config"
        self.answerer = answerer
        self.loader = loader
        self.desktop = desktop_available()
        self.can_ask = not no_interaction and answerer is not None and self.desktop
        # Show when run needs the editor's own dialog (research R14, 003 FR-053).
        self.can_show = self.can_ask and trigger is Trigger.EDITOR and parent is None
        self.action_can_ask = self.can_ask
        self.pass_number = 1
        self.repeat: ItemList | None = None
        self.override: Mapping[str, SettingValue] | None = None
        self.control = control
        self.external_stop = external_stop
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
        self.stop = control.stop_event
        if parent is None:
            self._deadline: float | None = None  # a time.monotonic() value
            self._ending: _RunEnd | None = None
            self._ending_at = 0.0
            self._last_external = 0.0
            self._waiting = 0
        self.closed = False
        self.depth = 0
        self.extra_depth = 0
        self.entries: list[LogEntry] = []
        self.logs: list[ActionLog] = []
        self.no_interaction = no_interaction
        if parent is None:
            self.sink.on_observer_error = lambda message: self.log(
                None, message, LogLevel.ERROR
            )

    def timeout_message(self) -> str:
        return (
            f"The run took longer than {describe_duration(self.root.workflow.timeout_seconds)}"
            " and was stopped."
        )

    def shift_deadline(self, seconds: float) -> None:
        if self.deadline is not None:
            self.deadline += seconds

    def _emit(self, event: events.Event) -> None:
        if self.parent is not None:
            return  # a nested run shows only log lines, under its parent action
        if (
            not self.closed
        ):  # an abandoned action thread must not write after the run ended
            self.sink.emit(redact_event(event, self.redactor))

    def log(
        self, index: int | None, message: str, level: LogLevel = LogLevel.INFO
    ) -> None:
        if self.closed:
            return
        if self.parent is not None:
            self.parent.log(self.parent_index, message, level)
            return
        message = self.redactor.apply(message)
        moment = now()
        self.entries.append(LogEntry(moment, index, self.depth, level, message))
        self._emit(
            events.LogEntry(self.run_id, moment, index, self.depth, level, message)
        )

    @contextmanager
    def log_group(self, index: int, title: str) -> Iterator[None]:
        if self.parent is not None:
            with self.parent.log_group(self.parent_index, title):
                yield
            return
        self.log(index, title)
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1

    def execute(self) -> RunSummary:
        workflow = self.workflow
        self.deadline = time.monotonic() + workflow.timeout_seconds
        self.control.set_state(RunState.RUNNING)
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
        return self._loop()

    def _loop(self) -> RunSummary:
        """Run the passes: one, plus one more for each `RepeatRun`."""
        items = self.input
        try:
            while True:
                try:
                    return self._pass(items)
                except _Repeat as again:
                    items = again.items
                    self.pass_number += 1
                    self.log(None, f"Pass {self.pass_number}")
                    # Later passes sit one level in, so the log shows where each began.
                    owner = self.parent or self
                    owner.depth += 1
                    self.extra_depth += 1
        finally:
            if self.parent is not None:
                self.parent.depth -= self.extra_depth

    def _pass(self, items: ItemList) -> RunSummary:
        workflow = self.workflow
        self.logs = [self._not_run(i, a) for i, a in enumerate(workflow.actions)]
        current = items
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
            if not self._gate(index):
                return self._ended()
            try:
                current = self._run_action(index, action, definition, name, current)
            except _ActionFailure as failure:
                if self.ending is not None:
                    return self._ended()
                label = action_label(index, action, definition)
                text = (
                    failure.message
                    if failure.whole
                    else f"{label} failed: {failure.message}"
                )
                return self._summary(
                    RunResult.FAILED,
                    failure.reason or Reason.ACTION_FAILED,
                    text,
                    None,
                )
        if self._check_ending() is not None:
            return self._ended()
        return self._summary(RunResult.SUCCEEDED, None, None, current)

    def _ended(self) -> RunSummary:
        ending = self.ending
        assert ending is not None  # noqa: S101
        return self._summary(ending.result, ending.reason, str(ending), None)

    def _check_ending(self, *, paused: bool = False) -> _RunEnd | None:
        """Decide whether the run must end now: stop, stop file, or deadline."""
        if self.ending is not None:
            return self.ending
        end: _RunEnd | None = None
        moment = time.monotonic()
        if (
            self.external_stop is not None
            and not self.stop.is_set()
            and moment - self.last_external >= EXTERNAL_POLL
        ):
            # ponytail: the stop file is polled every 250 ms, use inotify or a socket if stop latency matters (R10)
            self.last_external = moment
            if self.external_stop():
                self.control.stop()
        if self.stop.is_set():
            end = _RunEnd(RunResult.STOPPED, None, "The run was stopped.")
        elif (
            not paused
            and not self.waiting
            and self.deadline is not None
            and moment >= self.deadline
        ):
            end = _RunEnd(RunResult.FAILED, Reason.TIMED_OUT, self.timeout_message())
        if end is not None:
            self.ending = end
            self.ending_at = moment
            self.stop.set()  # after `ending`, so the action's own error cannot win
        return end

    def _gate(self, index: int) -> bool:
        """Between actions: end, pause, or step. False when the run must end."""
        if self.parent is not None:
            # ponytail: a nested run does not pause between its own actions, a pause waits for the parent's next action; add if long child workflows need it.
            return self._check_ending() is None
        control = self.control
        paused_at: float | None = None
        with control.cond:
            while True:
                if self._check_ending(paused=paused_at is not None) is not None:
                    break
                if not control.pause_requested:
                    break
                if control.steps:
                    control.steps -= 1
                    break
                if paused_at is None:
                    paused_at = time.monotonic()
                    control.set_state(RunState.PAUSED)
                    self._emit(events.Paused(self.run_id, now(), index))
                control.cond.wait(0.1)
            if paused_at is not None:
                if self.deadline is not None:
                    self.deadline += time.monotonic() - paused_at
                if self.ending is None:
                    control.set_state(RunState.RUNNING)
                    self._emit(events.Resumed(self.run_id, now(), index))
        return self.ending is None

    def _not_run(self, index: int, action: Action) -> ActionLog:
        definition = self.registry.get(action.definition)
        return ActionLog(
            index=index,
            action_id=action.id,
            definition=action.definition,
            name=action_name(action, definition),
            outcome=ActionOutcome.NOT_RUN,
        )

    def _raw_settings(
        self, action: Action, definition: ActionDefinition
    ) -> dict[str, SettingValue]:
        raw = {f.key: f.default for f in definition.settings}
        raw.update(action.settings)
        if self.override:
            known = {f.key for f in definition.settings}
            raw.update({k: v for k, v in self.override.items() if k in known})
        return raw

    def _settings(self, action: Action, definition: ActionDefinition) -> Settings:
        raw = self._raw_settings(action, definition)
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

    def _call(
        self,
        index: int,
        action: Action,
        definition: ActionDefinition,
        received: ItemList,
    ) -> tuple[ItemList, str | None]:
        """Run the action's code; the output, or the failure message."""
        output = ItemList.empty()
        self.repeat = None
        try:
            settings = self._settings(action, definition)
            returned = definition.run(received, settings, _Context(self, index))
            if not isinstance(returned, ItemList):
                return (
                    output,
                    "The action returned something that is not a list of items.",
                )
            message = self._wrong_kind(definition, returned)
            if definition.provides is not None:
                output = returned
            return output, message
        except StopRun as stop:
            end = _RunEnd(RunResult.STOPPED, None, str(stop) or "The run was stopped.")
            if self.ending is None:
                self.ending = end
                self.ending_at = time.monotonic()
            return output, str(end)
        except RepeatRun as again:
            self.repeat = again.items
            return again.items, None
        except ActionError as error:
            if isinstance(error, _RunEnd) and self.ending is None:
                self.ending = error
                self.ending_at = time.monotonic()
            return output, str(error)
        except Exception as error:
            self.log(index, f"Internal error: {type(error).__name__}", LogLevel.ERROR)
            return output, INTERNAL_ERROR

    def _supervised(
        self,
        index: int,
        action: Action,
        definition: ActionDefinition,
        received: ItemList,
    ) -> tuple[ItemList, str | None]:
        """Run the action in its own thread; wake every 100 ms to watch stop and the deadline.

        ponytail: an abandoned action thread keeps running until the process exits, run editor runs in a child process if that leaks (R12).
        """
        box: list[tuple[ItemList, str | None]] = []
        thread = threading.Thread(
            target=lambda: box.append(self._call(index, action, definition, received)),
            daemon=True,
        )
        thread.start()
        while thread.is_alive():
            thread.join(0.1)
            ending = self._check_ending()
            if (
                ending is not None
                and time.monotonic() - self.ending_at >= self.ABANDON_AFTER
            ):
                break
        if thread.is_alive():
            message = self.ending.args[0] if self.ending else INTERNAL_ERROR
            return ItemList.empty(), str(message)
        return box[0]

    def _needs_person(self, action: Action, definition: ActionDefinition) -> bool:
        if definition.needs_person:
            return True
        rule = definition.needs_person_when
        return (
            rule is not None
            and self._raw_settings(action, definition).get(rule[0]) == rule[1]
        )

    def _ask_show(
        self, index: int, action: Action, definition: ActionDefinition
    ) -> Mapping[str, SettingValue]:
        """Show when run: pause, emit `ShowWhenRun`, wait for Continue or Cancel (FR-074)."""
        control = self.control
        raw = self._raw_settings(action, definition)
        shown = {
            f.key: HIDDEN if f.secret and raw.get(f.key) else raw.get(f.key, f.default)
            for f in definition.settings
        }
        began = time.monotonic()
        answer: ShowAnswer | None = None
        with control.cond:
            control.answer = None
            self.waiting += 1
            control.set_state(RunState.WAITING_FOR_ANSWER)
        try:
            self._emit(
                events.ShowWhenRun(
                    self.run_id, now(), index, shown, definition.settings
                )
            )
            with control.cond:
                while control.answer is None:
                    if self._check_ending(paused=True) is not None:
                        break
                    control.cond.wait(0.1)
                answer, control.answer = control.answer, None
        finally:
            with control.cond:
                self.shift_deadline(time.monotonic() - began)
                self.waiting -= 1
                if not self.waiting and self.ending is None:
                    control.set_state(RunState.RUNNING)
        if self.ending is None and (answer is None or answer.settings is None):
            self.ending = _RunEnd(RunResult.STOPPED, None, "The run was cancelled.")
            self.ending_at = time.monotonic()
            control.stop()
        if self.ending is not None or answer is None or answer.settings is None:
            raise _ActionFailure("")  # the run ends; `_pass` reads `ending`
        return answer.settings

    def _run_action(
        self,
        index: int,
        action: Action,
        definition: ActionDefinition,
        name: str,
        items: ItemList,
    ) -> ItemList:
        shown = action.show_when_run and definition.can_show_when_run
        self.override = None
        if shown and self.can_show:
            self.override = self._ask_show(index, action, definition)
        try:
            return self._run_prepared(index, action, definition, name, items, shown)
        finally:
            self.override = None

    def _run_prepared(
        self,
        index: int,
        action: Action,
        definition: ActionDefinition,
        name: str,
        items: ItemList,
        shown: bool,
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
        reason: Reason | None = None
        # "If nobody can answer" (FR-017, FR-074): decided before the action's code runs.
        needs = self._needs_person(action, definition)
        nobody = (needs and not self.can_ask) or (
            shown and not self.can_show and self.parent is None
        )
        if message is None and nobody:
            choice = self._raw_settings(action, definition).get(IF_NOBODY_CAN_ANSWER)
            if choice != "use_default":
                label = action_label(index, action, definition)
                message = f"{label} needs someone to answer, but nobody can."
                reason = Reason.NOBODY_CAN_ANSWER
        self.action_can_ask = self.can_ask and not (needs and not self.can_ask)
        output = ItemList.empty()
        if message is None:
            output, message = self._supervised(index, action, definition, received)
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
            raise _ActionFailure(message, reason=reason, whole=reason is not None)
        self.logs[index] = replace(
            base, outcome=ActionOutcome.SUCCEEDED, output_count=len(output.values)
        )
        self._emit(events.ActionFinished(self.run_id, ended, index, duration, output))
        if self.repeat is not None:
            repeat, self.repeat = self.repeat, None
            raise _Repeat(repeat)
        return output

    # -- nested runs ---------------------------------------------------

    def _targets(self, workflow: Workflow) -> list[str]:
        """Workflow ids the enabled actions name in a Workflow setting (not variables)."""
        found: list[str] = []
        for action in workflow.actions:
            definition = self.registry.get(action.definition)
            if definition is None or action.disabled:
                continue
            raw = {f.key: f.default for f in definition.settings} | dict(
                action.settings
            )
            for field in definition.settings:
                value = raw.get(field.key)
                if (
                    field.type is FieldType.WORKFLOW
                    and isinstance(value, str)
                    and value
                    and "{" not in value
                ):
                    found.append(value)
        return found

    def _check_nested(self, workflow: Workflow, path: tuple[str, ...]) -> None:
        assert self.loader is not None  # noqa: S101
        if len(path) - 1 > MAX_NESTING:
            raise ActionError(
                f"Workflows are nested more than {MAX_NESTING} levels deep."
            )
        for target in self._targets(workflow):
            if target in path:
                raise ActionError(
                    f'"{workflow.name}" would run "{target}" again, which starts a loop.'
                )
            self._check_nested(self.loader(target), (*path, target))

    def run_nested(self, index: int, workflow_id: str, items: ItemList) -> ItemList:
        """`ctx.run_workflow`: run another stored workflow here, with this run's control and deadline."""
        if self.loader is None:
            raise ActionError("Running another workflow is not possible here.")
        if workflow_id in self.chain:
            raise ActionError("That workflow is already running, which starts a loop.")
        child = self.loader(workflow_id)
        self._check_nested(child, (*self.chain, workflow_id))
        variables = RunVariables(
            child.variables, {}, now(), self.home, self.config_home
        )
        for value in variables.secret_values():
            self.redactor.add(value)
        run = _Run(
            self.registry,
            child,
            self.run_id,
            self.trigger,
            items,
            self.working_dir,
            self.sink,
            variables,
            self.redactor,
            self.home,
            self.control,
            self.external_stop,
            config_home=self.config_home,
            answerer=self.answerer,
            no_interaction=self.no_interaction,
            loader=self.loader,
            parent=self,
            parent_index=index,
            chain=self.chain,
        )
        run.ABANDON_AFTER = self.ABANDON_AFTER
        with self.log_group(index, child.name):
            summary = run._loop()
        if self.ending is not None:
            raise self.ending
        if summary.result is not RunResult.SUCCEEDED:
            raise ActionError(f'"{child.name}" failed: {summary.message}')
        return summary.output or ItemList.empty()

    def _summary(
        self,
        result: RunResult,
        reason: Reason | None,
        message: str | None,
        output: ItemList | None,
    ) -> RunSummary:
        self.closed = True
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
    ABANDON_AFTER = _Run.ABANDON_AFTER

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
        event_variables: Mapping[str, str] | None = None,
        home: Path | None = None,
        config_home: Path | None = None,
        redactor: Redactor | None = None,
        control: RunControl | None = None,
        start_paused: bool = False,
        external_stop: Callable[[], bool] | None = None,
        no_interaction: bool = False,
        answerer: Answerer | None = None,
        load_workflow: WorkflowLoader | None = None,
    ) -> RunSummary:
        control = control or RunControl()
        if start_paused:
            control.pause()
        home = home or Path(os.environ.get("HOME") or Path.home())
        variables = RunVariables(
            workflow.variables,
            overrides or {},
            now(),
            home,
            config_home or home / ".config",
            event_variables=event_variables,
        )
        redactor = redactor or Redactor()
        for value in variables.secret_values():
            redactor.add(value)
        run = _Run(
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
            control,
            external_stop,
            config_home=config_home,
            answerer=answerer,
            no_interaction=no_interaction,
            loader=load_workflow,
        )
        run.ABANDON_AFTER = self.ABANDON_AFTER
        try:
            return run.execute()
        finally:
            run.closed = True
            control.set_state(RunState.FINISHED)
