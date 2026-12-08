"""`ctx.run_host`: logging, stop and deadline, error mapping (FR-067, contracts/host-bridge.md)."""

import threading
import time
from pathlib import Path

import pytest

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import ActionDefinition, RunContext, Settings
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    ItemList,
    Reason,
    RunResult,
    Trigger,
    Workflow,
)
from bazzite_scheduler.engine.runner import Runner, RunSummary
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import (
    HostCommand,
    HostResult,
    HostStopped,
    HostTimeout,
    HostUnreachable,
)
from tests.unit.builders import make_action, make_workflow, new_id
from tests.unit.fake_actions import make_definition, make_registry


class FakeBridge:
    def __init__(self, result: HostResult | Exception) -> None:
        self.result = result
        self.calls: list[tuple[HostCommand, threading.Event | None, float | None]] = []

    def __call__(
        self,
        command: HostCommand,
        *,
        stop: threading.Event | None = None,
        deadline: float | None = None,
    ) -> HostResult:
        self.calls.append((command, stop, deadline))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def host_action(**call: object) -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.mark_secret("s3cr3t")
        ctx.run_host("echo", ("hello world", "s3cr3t", "it's"), **call)  # type: ignore[arg-type]
        return items

    return make_definition("test.host", run=run)


def go(
    definition: ActionDefinition, seen: list[events.Event] | None = None
) -> tuple[RunSummary, Workflow]:
    workflow = make_workflow([make_action("test.host")])
    summary = Runner(make_registry(definition)).run(
        workflow,
        run_id=new_id(),
        trigger=Trigger.COMMAND_LINE,
        working_dir=Path.home(),
        sink=EventSink([seen.append] if seen is not None else []),
    )
    return summary, workflow


def messages(summary: RunSummary) -> list[str]:
    return [entry.message for entry in summary.log]


def test_logs_before_and_after_with_quoting_and_redaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeBridge(HostResult(0, "", ""))
    monkeypatch.setattr(bridge, "run", fake)
    summary, _ = go(host_action())
    assert summary.result is RunResult.SUCCEEDED
    first, second = messages(summary)
    assert first == "Running on host: echo 'hello world' [hidden] 'it'\"'\"'s'"
    assert second.startswith("Finished with status 0 in ") and second.endswith(" ms")


def test_in_app_logs_running_in_app(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeBridge(HostResult(0, "", ""))
    monkeypatch.setattr(bridge, "run", fake)
    summary, _ = go(host_action(in_app=True))
    assert messages(summary)[0].startswith("Running in app: echo ")
    assert fake.calls[0][0].in_app


def test_passes_stop_event_and_the_run_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeBridge(HostResult(0, "", ""))
    monkeypatch.setattr(bridge, "run", fake)
    go(host_action(timeout=5.0, cwd=Path("/tmp"), stdin="in", env={"A": "b"}))
    command, stop, deadline = fake.calls[0]
    assert isinstance(stop, threading.Event) and not stop.is_set()
    assert deadline is not None and deadline > time.monotonic()  # the run's limit
    assert (command.timeout, command.cwd, command.stdin, command.env) == (
        5.0,
        Path("/tmp"),
        "in",
        {"A": "b"},
    )


def test_deadline_timeout_is_a_timed_out_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bridge, "run", FakeBridge(HostTimeout(3, by_deadline=True)))
    summary, _ = go(host_action())
    assert (summary.result, summary.reason) == (RunResult.FAILED, Reason.TIMED_OUT)


def test_own_timeout_is_an_action_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bridge, "run", FakeBridge(HostTimeout(3, by_deadline=False)))
    summary, _ = go(host_action())
    assert (summary.result, summary.reason) == (RunResult.FAILED, Reason.ACTION_FAILED)
    assert "took longer than 3 seconds" in (summary.message or "")


def test_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bridge, "run", FakeBridge(HostStopped()))
    summary, _ = go(host_action())
    assert summary.result is RunResult.STOPPED


def test_unreachable_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bridge, "run", FakeBridge(HostUnreachable()))
    seen: list[events.Event] = []
    summary, _ = go(host_action(), seen)
    assert summary.reason is Reason.ACTION_FAILED
    assert summary.message == (
        'Action 1 "Fake" failed: Bazzite Scheduler cannot reach the host system.'
    )
    assert any(isinstance(e, events.ActionFailed) for e in seen)


def test_a_nul_byte_in_an_argument_fails_the_action_with_a_plain_message() -> None:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.run_host("echo", ("a\0b",))
        return items

    summary, _ = go(make_definition("test.host", run=run))
    assert summary.result is RunResult.FAILED
    assert summary.message is not None and "NUL byte" in summary.message
    assert "internal error" not in summary.message
