"""Schedule failure alerts contain only workflow metadata."""

import json

import pytest

from bazzite_scheduler.engine.model import Reason, RunResult
from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers.failure_notice import send_run_failed
from tests.unit.builders import make_record, make_workflow


def test_failure_notice_has_default_action_and_no_run_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow = make_workflow()
    record = make_record(
        workflow.id,
        result=RunResult.FAILED,
        reason=Reason.NEEDS_REVIEW,
        message="sensitive run output",
    )
    commands: list[bridge.HostCommand] = []

    def send(command: bridge.HostCommand) -> bridge.HostResult:
        commands.append(command)
        return bridge.HostResult(0, "", "")

    monkeypatch.setattr(bridge, "run", send)
    assert send_run_failed(workflow, record)
    (command,) = commands
    assert command.in_app
    assert command.args[-1] == "notify"
    assert command.stdin is not None
    data = json.loads(command.stdin)
    assert data["id"] == f"failed-{workflow.id}"
    assert data["default_action"] == {
        "action": "app.show-run",
        "target": f"{workflow.id}/{record.run_id}",
    }
    assert "sensitive run output" not in command.stdin


def test_skips_do_not_send_failure_notice(monkeypatch: pytest.MonkeyPatch) -> None:
    workflow = make_workflow()
    record = make_record(
        workflow.id, result=RunResult.SKIPPED, reason=Reason.ALREADY_RUNNING
    )

    def send(command: bridge.HostCommand) -> bridge.HostResult:
        pytest.fail("Overlap skip must not send a notification")

    monkeypatch.setattr(bridge, "run", send)
    assert not send_run_failed(workflow, record)


def test_loop_guard_skip_sends_a_pause_notice(monkeypatch: pytest.MonkeyPatch) -> None:
    workflow = make_workflow()
    record = make_record(
        workflow.id, result=RunResult.SKIPPED, reason=Reason.LOOP_GUARD
    )
    commands: list[bridge.HostCommand] = []

    def send(command: bridge.HostCommand) -> bridge.HostResult:
        commands.append(command)
        return bridge.HostResult(0, "", "")

    monkeypatch.setattr(bridge, "run", send)
    assert send_run_failed(workflow, record)
    (command,) = commands
    assert command.stdin is not None
    assert json.loads(command.stdin)["body"] == "Paused: it kept triggering itself."
