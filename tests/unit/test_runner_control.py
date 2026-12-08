"""Stop, timeout, pause, and step (FR-036 to FR-038, SC-002)."""

import threading
import time
from pathlib import Path

import pytest

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import ActionDefinition, RunContext, Settings
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    ActionOutcome,
    ItemList,
    Reason,
    RunResult,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.runner import RunControl, Runner, RunState, RunSummary
from tests.unit.builders import make_action, make_workflow, new_id
from tests.unit.fake_actions import make_definition, make_registry


class Probe:
    """Collects events and lets a test wait for one."""

    def __init__(self) -> None:
        self.events: list[events.Event] = []
        self.changed = threading.Condition()

    def __call__(self, event: events.Event) -> None:
        with self.changed:
            self.events.append(event)
            self.changed.notify_all()

    def count(self, kind: type[events.Event]) -> int:
        return sum(isinstance(e, kind) for e in self.events)

    def wait_for(self, kind: type[events.Event], count: int = 1) -> None:
        with self.changed:
            assert self.changed.wait_for(lambda: self.count(kind) >= count, timeout=5)

    def names(self) -> list[str]:
        return [
            type(e).__name__ for e in self.events if not isinstance(e, events.LogEntry)
        ]


class Session:
    """A run in a worker thread."""

    def __init__(
        self, workflow: Workflow, *definitions: ActionDefinition, **options: object
    ) -> None:
        self.probe = Probe()
        self.control = RunControl()
        self.summary: RunSummary | None = None
        self.finished = threading.Event()

        def work() -> None:
            self.summary = Runner(make_registry(*definitions)).run(
                workflow,
                run_id=new_id(),
                trigger=Trigger.COMMAND_LINE,
                working_dir=Path.home(),
                sink=EventSink([self.probe]),
                control=self.control,
                **options,  # type: ignore[arg-type]
            )
            self.finished.set()

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def result(self, timeout: float = 15) -> RunSummary:
        assert self.finished.wait(timeout)
        assert self.summary is not None
        return self.summary


def waiting(started: threading.Event | None = None) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        if started:
            started.set()
        while not ctx.stop_requested():
            time.sleep(0.01)
        return items

    return make_definition("test.wait", name="Wait", run=run)


def quick(id: str = "test.quick") -> ActionDefinition:
    return make_definition(id, name="Quick")


def outcomes(summary: RunSummary) -> list[ActionOutcome]:
    return [a.outcome for a in summary.actions]


def test_stop_ends_the_run_and_sets_the_actions_stop_event() -> None:
    started = threading.Event()
    workflow = make_workflow([make_action("test.wait"), make_action("test.quick")])
    session = Session(workflow, waiting(started), quick())
    assert started.wait(5)
    begun = time.monotonic()
    session.control.stop()
    summary = session.result()
    assert time.monotonic() - begun < 2
    assert (summary.result, summary.reason) == (RunResult.STOPPED, None)
    assert summary.message == "The run was stopped."
    assert outcomes(summary) == [ActionOutcome.SUCCEEDED, ActionOutcome.NOT_RUN]
    assert session.control.state is RunState.FINISHED


def test_an_action_that_ignores_stop_is_abandoned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Runner, "ABANDON_AFTER", 0.3)
    started = threading.Event()

    def stubborn(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        started.set()
        time.sleep(30)
        return items

    workflow = make_workflow([make_action("test.stubborn"), make_action("test.quick")])
    session = Session(workflow, make_definition("test.stubborn", run=stubborn), quick())
    assert started.wait(5)
    session.control.stop()
    summary = session.result(5)
    assert summary.result is RunResult.STOPPED
    assert outcomes(summary) == [ActionOutcome.FAILED, ActionOutcome.NOT_RUN]


def test_timeout_fails_the_run_and_sets_the_stop_event() -> None:
    workflow = make_workflow([make_action("test.wait")], timeout_seconds=1)
    session = Session(workflow, waiting())
    started = time.monotonic()
    summary = session.result()
    assert 0.9 < time.monotonic() - started < 4
    assert (summary.result, summary.reason) == (RunResult.FAILED, Reason.TIMED_OUT)
    assert summary.message == "The run took longer than 1 second and was stopped."


def test_external_stop_request() -> None:
    flag = threading.Event()
    workflow = make_workflow([make_action("test.wait")])
    session = Session(workflow, waiting(), external_stop=flag.is_set)
    time.sleep(0.2)
    flag.set()
    assert session.result().result is RunResult.STOPPED


def test_pause_takes_effect_between_actions() -> None:
    first_started = threading.Event()
    release = threading.Event()

    def slow(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        first_started.set()
        release.wait(5)
        return items

    workflow = make_workflow([make_action("test.slow"), make_action("test.quick")])
    session = Session(workflow, make_definition("test.slow", run=slow), quick())
    assert first_started.wait(5)
    session.control.pause()
    assert not session.probe.count(
        events.Paused
    )  # the running action is not interrupted
    release.set()
    session.probe.wait_for(events.Paused)
    paused = next(e for e in session.probe.events if isinstance(e, events.Paused))
    assert paused.next_index == 1
    assert session.control.state is RunState.PAUSED
    assert session.probe.count(events.ActionStarted) == 1
    session.control.resume()
    summary = session.result()
    assert summary.result is RunResult.SUCCEEDED
    assert "Resumed" in session.probe.names()


def test_step_runs_exactly_one_action_then_pauses_again() -> None:
    workflow = make_workflow([make_action("test.quick") for _ in range(3)])
    session = Session(workflow, quick(), start_paused=True)
    session.probe.wait_for(events.Paused)
    assert session.probe.count(events.ActionStarted) == 0
    session.control.step()
    session.probe.wait_for(events.Paused, 2)
    names = session.probe.names()
    assert names[names.index("Paused") :] == [
        "Paused", "Resumed", "ActionStarted", "ActionFinished", "Paused",
    ]  # fmt: skip
    session.control.resume()
    summary = session.result()
    assert outcomes(summary) == [ActionOutcome.SUCCEEDED] * 3


def test_start_paused_pauses_before_the_first_action() -> None:
    session = Session(
        make_workflow([make_action("test.quick")]), quick(), start_paused=True
    )
    session.probe.wait_for(events.Paused)
    paused = next(e for e in session.probe.events if isinstance(e, events.Paused))
    assert paused.next_index == 0
    session.control.resume()
    assert session.result().result is RunResult.SUCCEEDED


def test_stop_while_paused_marks_the_rest_not_run() -> None:
    workflow = make_workflow([make_action("test.quick") for _ in range(2)])
    session = Session(workflow, quick(), start_paused=True)
    session.probe.wait_for(events.Paused)
    session.control.stop()
    summary = session.result(5)
    assert summary.result is RunResult.STOPPED
    assert outcomes(summary) == [ActionOutcome.NOT_RUN] * 2


def test_paused_time_does_not_count_toward_the_timeout() -> None:
    workflow = make_workflow([make_action("test.quick")], timeout_seconds=1)
    session = Session(workflow, quick(), start_paused=True)
    session.probe.wait_for(events.Paused)
    time.sleep(1.5)
    session.control.resume()
    assert session.result().result is RunResult.SUCCEEDED


def test_step_while_running_pauses_after_the_current_action() -> None:
    gate = threading.Event()

    def hold(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        gate.wait(5)
        return items

    workflow = make_workflow([make_action("test.hold"), make_action("test.quick")])
    session = Session(workflow, make_definition("test.hold", run=hold), quick())
    session.probe.wait_for(events.ActionStarted)
    session.control.step()
    gate.set()
    session.probe.wait_for(events.Paused)
    assert session.probe.count(events.ActionStarted) == 1
    session.control.stop()
    session.result(5)
