"""One run as the editor shows it: states, card outcomes, log rows, and status texts (data-model: RunSession)."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import (
    ActionOutcome,
    ItemList,
    Kind,
    LogEntry,
    LogLevel,
    Reason,
    RunRecord,
    RunResult,
    Trigger,
)

MAX_RESULT_VALUES = 200


class RunOrigin(StrEnum):
    EDITOR = "editor"
    ELSEWHERE = "elsewhere"


class UiRunState(StrEnum):
    IDLE = "idle"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    WAITING_FOR_ANSWER = "waiting_for_answer"
    STOPPING = "stopping"


@dataclass(frozen=True)
class ResultsView:
    """The items an action produced, from the already redacted output (FR-034)."""

    kind: Kind
    count: int
    first_values: tuple[str, ...]
    more: int


@dataclass(frozen=True)
class ActionState:
    """What a run did to one action; `outcome` is None while the action runs."""

    outcome: ActionOutcome | None = None
    duration_ms: int | None = None
    error: str | None = None
    results: ResultsView | None = None


@dataclass(frozen=True)
class LogRow:
    time: str
    depth: int
    level: LogLevel
    icon_name: str
    message: str
    duration_ms: int | None = None
    index: int | None = None


@dataclass(frozen=True)
class StatusLine:
    text: str
    spinner: bool
    warning_count: int = 0


@dataclass(frozen=True)
class ButtonStates:
    run: bool
    step: bool
    stop: bool
    editable: bool


LEVEL_ICONS = {
    LogLevel.INFO: "dialog-information-symbolic",
    LogLevel.WARNING: "dialog-warning-symbolic",
    LogLevel.ERROR: "dialog-error-symbolic",
}
LEVEL_LABELS = {
    LogLevel.INFO: "",
    LogLevel.WARNING: "Warning: ",
    LogLevel.ERROR: "Error: ",
}

ACTIVE = (
    UiRunState.RUNNING,
    UiRunState.PAUSED,
    UiRunState.WAITING_FOR_ANSWER,
    UiRunState.STOPPING,
)


def format_duration(milliseconds: int) -> str:
    """ "0.4 s", "12 s", "3 min 5 s"."""
    seconds = milliseconds / 1000
    if seconds < 10:
        return f"{seconds:.1f} s"
    if seconds < 60:
        return f"{round(seconds)} s"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s"


def _results(output: ItemList) -> ResultsView:
    values = output.values
    return ResultsView(
        output.kind,
        len(values),
        values[:MAX_RESULT_VALUES],
        max(0, len(values) - MAX_RESULT_VALUES),
    )


def _with_duration(rows: list[LogRow], index: int, milliseconds: int) -> None:
    """The first row of an action is its title row; it gets the action's duration."""
    for position, row in enumerate(rows):
        if row.index == index:
            if row.duration_ms is None:
                rows[position] = replace(row, duration_ms=milliseconds)
            return


def _action_row(time: datetime, index: int, text: str, level: LogLevel) -> LogRow:
    return LogRow(f"{time:%H:%M:%S}", 0, level, LEVEL_ICONS[level], text, None, index)


def rows_from_record(record: RunRecord) -> list[LogRow]:
    """The log rows of a stored run record: one row per action that ran, with its duration, and its log entries nested under it."""
    own = [e for e in record.log if e.action_index is not None]
    loose = [e for e in record.log if e.action_index is None]
    rows: list[LogRow] = []

    def entry_row(entry: LogEntry, depth: int) -> LogRow:
        return LogRow(
            f"{entry.time:%H:%M:%S}",
            depth,
            entry.level,
            LEVEL_ICONS[entry.level],
            entry.message,
            None,
            entry.action_index,
        )

    for action in record.actions:
        if action.outcome is ActionOutcome.NOT_RUN:
            continue
        stamp = action.started or record.started
        while loose and loose[0].time <= stamp:
            rows.append(entry_row(loose.pop(0), 0))
        text = action.name
        if action.outcome is ActionOutcome.SKIPPED:
            text = f"{text} (skipped)"
        row = _action_row(stamp, action.index, text, LogLevel.INFO)
        rows.append(replace(row, duration_ms=action.duration_ms))
        rows.extend(
            entry_row(e, e.depth + 1) for e in own if e.action_index == action.index
        )
        if action.outcome is ActionOutcome.FAILED and action.message:
            rows.append(
                LogRow(
                    f"{(action.ended or stamp):%H:%M:%S}",
                    1,
                    LogLevel.ERROR,
                    LEVEL_ICONS[LogLevel.ERROR],
                    action.message,
                    None,
                    action.index,
                )
            )
    rows.extend(entry_row(e, 0) for e in loose)
    return rows


def log_text(rows: list[LogRow]) -> str:
    """Rows as plain text for Copy Log: one line per row, two spaces of indent per depth."""
    return "\n".join(
        f"{'  ' * row.depth}{row.time}  {LEVEL_LABELS[row.level]}{row.message}"
        for row in rows
    )


class EditSource(Protocol):
    def subscribe_edits(self, callback: Callable[[], None]) -> Callable[[], None]: ...


class RunSession:
    """Turns 001 events into card outcomes, a status line, and log rows. Pure: no threads, no Gtk."""

    def __init__(self, origin: RunOrigin = RunOrigin.EDITOR) -> None:
        self.run_id: str | None = None
        self.origin = origin
        self.trigger: Trigger | None = None
        self.state = UiRunState.IDLE
        self.total = 0
        self.current: int | None = None
        self.next_index: int | None = None
        self.per_action: dict[int, ActionState] = {}
        self.names: dict[int, str] = {}
        self.log: list[LogRow] = []
        self.pending_question: events.ShowWhenRun | None = None
        self.result: RunResult | None = None
        self.reason: Reason | None = None
        self.message: str | None = None
        self.elapsed_ms: int | None = None
        self._started: datetime | None = None
        self._failed: int | None = None
        self.cards_shown = False
        self._subscribers: list[Callable[[], None]] = []

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._subscribers.append(callback)

        def unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return unsubscribe

    def _notify(self) -> None:
        for callback in list(self._subscribers):
            callback()

    # Commands from the window

    def begin(self) -> None:
        """Run or Step was pressed and the checks passed: wait for `RunStarted`."""
        if self.state is UiRunState.IDLE:
            self.state = UiRunState.STARTING
            self._failed = None
            self.result = self.reason = self.message = None
            # A refused start emits only RunFinished, so the last run's rows and card states must not outlive this press.
            self.run_id = None
            self.log = []
            self.per_action = {}
            self.names = {}
            self.current = self.next_index = None
            self.cards_shown = False
            self._notify()

    def request_stop(self) -> None:
        if self.state in ACTIVE:
            self.state = UiRunState.STOPPING
            self._notify()

    def answered(self) -> None:
        """The Show when run dialog was answered; the runner goes on."""
        self.pending_question = None
        if self.state is UiRunState.WAITING_FOR_ANSWER:
            self.state = UiRunState.RUNNING
        self._notify()

    def abort(self, message: str) -> None:
        """The run could not even start (the workflow could not be loaded, an internal error): back to idle with a failed result."""
        self.state = UiRunState.IDLE
        self.result = RunResult.FAILED
        self.reason = None
        self.message = message
        self._failed = None
        self.pending_question = None
        self.current = self.next_index = None
        self.elapsed_ms = 0
        self._notify()

    def finish_with_record(self, record: RunRecord) -> None:
        """Replace the live log with the stored record's (FR-044), once the run has finished."""
        if self.finished and record.run_id == self.run_id:
            self.log = rows_from_record(record)
            self._notify()

    def clear_card_states(self) -> None:
        """An edit wipes the outcomes of the last editor run (FR-055)."""
        if self.state is UiRunState.IDLE and self.cards_shown:
            self.cards_shown = False
            self.per_action = {}
            self.current = None
            self.next_index = None
            self._notify()

    def watch(self, document: EditSource) -> Callable[[], None]:
        """Clear the card states after every applied edit of `document` (FR-055)."""
        return document.subscribe_edits(self.clear_card_states)

    def set_elsewhere(self, trigger: Trigger | None) -> None:
        """A run started by another process holds this workflow (or no longer does)."""
        if (
            self.state in (UiRunState.IDLE, UiRunState.STARTING)
            or self.origin is RunOrigin.ELSEWHERE
        ):
            self.origin = RunOrigin.ELSEWHERE if trigger else RunOrigin.EDITOR
            self.trigger = trigger
            self.state = UiRunState.RUNNING if trigger else UiRunState.IDLE
            self._notify()

    # Events

    def apply(self, event: events.Event) -> None:
        match event:
            case events.RunStarted():
                self._start(event)
            case events.ActionStarted():
                self.current = event.index
                self.names[event.index] = event.name
                self.per_action[event.index] = ActionState()
                self.log.append(
                    _action_row(event.time, event.index, event.name, LogLevel.INFO)
                )
            case events.ActionFinished():
                _with_duration(self.log, event.index, event.duration_ms)
                self.per_action[event.index] = ActionState(
                    ActionOutcome.SUCCEEDED,
                    event.duration_ms,
                    None,
                    _results(event.output),
                )
            case events.ActionFailed():
                _with_duration(self.log, event.index, event.duration_ms)
                self._failed = event.index
                self.per_action[event.index] = ActionState(
                    ActionOutcome.FAILED, event.duration_ms, event.message
                )
                self.log.append(
                    LogRow(
                        f"{event.time:%H:%M:%S}",
                        1,
                        LogLevel.ERROR,
                        LEVEL_ICONS[LogLevel.ERROR],
                        event.message,
                        None,
                        event.index,
                    )
                )
            case events.ActionSkipped():
                self.names[event.index] = event.name
                self.per_action[event.index] = ActionState(ActionOutcome.SKIPPED)
                self.log.append(
                    _action_row(
                        event.time,
                        event.index,
                        f"{event.name} (skipped)",
                        LogLevel.INFO,
                    )
                )
            case events.LogEntry():
                self.log.append(
                    LogRow(
                        f"{event.time:%H:%M:%S}",
                        # An action's entries sit one level under its own row.
                        event.depth + (event.index is not None),
                        event.level,
                        LEVEL_ICONS[event.level],
                        event.message,
                        None,
                        event.index,
                    )
                )
            case events.Paused():
                # A late event must not undo Stopping.
                if self.state is not UiRunState.STOPPING:
                    self.state = UiRunState.PAUSED
                    self.next_index = event.next_index
            case events.Resumed():
                if self.state is not UiRunState.STOPPING:
                    self.state = UiRunState.RUNNING
                    self.next_index = None
            case events.ShowWhenRun():
                # A stopping run needs no answer: the runner ends the wait itself.
                if self.state is not UiRunState.STOPPING:
                    self.state = UiRunState.WAITING_FOR_ANSWER
                    self.pending_question = event
            case events.RunFinished():
                self._finish(event)
            case _:
                return
        self._notify()

    def _start(self, event: events.RunStarted) -> None:
        self.run_id = event.run_id
        self.origin = RunOrigin.EDITOR
        self.trigger = event.trigger
        self.state = UiRunState.RUNNING
        self.total = event.action_count
        self.current = None
        self.next_index = None
        self.per_action = {}
        self.names = {}
        self.log = []
        self.pending_question = None
        self.result = self.reason = self.message = self.elapsed_ms = None
        self._started = event.time
        self._failed = None
        self.cards_shown = True

    def _finish(self, event: events.RunFinished) -> None:
        self.run_id = event.run_id
        self.state = UiRunState.IDLE
        self.result = event.result
        self.reason = event.reason
        self.message = event.message
        self.pending_question = None
        self.next_index = None
        self.current = None
        started = self._started
        self.elapsed_ms = (
            round((event.ended - started).total_seconds() * 1000) if started else 0
        )

    # Views

    @property
    def finished(self) -> bool:
        return self.state is UiRunState.IDLE and self.result is not None

    def status_line(self, warning_count: int = 0) -> StatusLine:
        return StatusLine(
            self._status_text(), self.state is UiRunState.RUNNING, warning_count
        )

    def _status_text(self) -> str:
        if self.origin is RunOrigin.ELSEWHERE and self.state is not UiRunState.IDLE:
            trigger = self.trigger.value if self.trigger else "elsewhere"
            return f"Running from {trigger}"
        match self.state:
            case UiRunState.IDLE:
                return self._finished_text()
            case UiRunState.STARTING:
                return "Starting"
            case UiRunState.PAUSED:
                return "Workflow paused"
            case UiRunState.STOPPING:
                return "Stopping"
            case _:
                if self.current is None:
                    return "Running"
                name = self.names.get(self.current, "")
                return f"Running: {name} ({self.current + 1} of {self.total})"

    def _finished_text(self) -> str:
        match self.result:
            case None:
                return "Ready"
            case RunResult.SUCCEEDED:
                return f"Workflow completed in {format_duration(self.elapsed_ms or 0)}"
            case RunResult.STOPPED:
                return "Workflow stopped"
            case RunResult.SKIPPED:
                if self.reason is Reason.ALREADY_RUNNING:
                    return "This workflow is already running"
                return self.message or "Workflow skipped"
            case _:
                if self.reason is Reason.TIMED_OUT:
                    return "Workflow failed: Timed out"
                if self._failed is not None:
                    return (
                        f"Workflow failed: {self.names.get(self._failed, 'an action')}"
                    )
                return (
                    f"Workflow failed: {self.message}"
                    if self.message
                    else "Workflow failed"
                )

    def buttons(self, active_elsewhere: bool = False) -> ButtonStates:
        """Which of Run, Step, Stop work, and whether the canvas can be edited."""
        state = self.state
        if self.origin is RunOrigin.ELSEWHERE and state is not UiRunState.IDLE:
            active_elsewhere, state = True, UiRunState.IDLE
        table = {
            UiRunState.IDLE: ButtonStates(True, True, active_elsewhere, True),
            UiRunState.STARTING: ButtonStates(False, False, False, False),
            UiRunState.RUNNING: ButtonStates(False, True, True, False),
            UiRunState.PAUSED: ButtonStates(True, True, True, False),
            UiRunState.WAITING_FOR_ANSWER: ButtonStates(False, False, True, False),
            UiRunState.STOPPING: ButtonStates(False, False, False, False),
        }
        return table[state]

    def log_text(self) -> str:
        """The log as plain text for Copy Log."""
        return log_text(self.log)
