"""Automatic notifications honor interaction and only announce actual starts."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.events import RunStarted
from bazzite_scheduler.engine.hooks import RUN, Quiet, Skip
from bazzite_scheduler.engine.model import NO_ITEMS, Reason, Trigger, Workflow
from bazzite_scheduler.engine.notifications import Notification
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import automatic, schedule_run

FIXTURE = Path("tests/fixtures/workflows/v1/scheduled_daily.json")
NOW = datetime(2026, 12, 11, tzinfo=UTC)


def _workflow(*, ask: bool) -> Workflow:
    stored = WorkflowStore().load_path(FIXTURE)
    return replace(
        stored,
        trigger=replace(
            stored.trigger,
            extra={
                **stored.trigger.extra,
                "ask_before_running": ask,
                "notify_when_run": True,
            },
        ),
    )


@pytest.mark.parametrize(
    ("can_ask", "desktop"), [(False, "GNOME"), (True, "gamescope")]
)
def test_no_interaction_and_gaming_mode_skip_without_sending(
    monkeypatch: pytest.MonkeyPatch,
    can_ask: bool,
    desktop: str,
) -> None:
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    workflow = _workflow(ask=True)

    def unavailable(*_: object) -> automatic.AskResult:
        raise AssertionError("A prompt must not be sent")

    decision = automatic.pre_run(
        workflow,
        NOW,
        can_ask=can_ask,
        trigger_line="Schedule",
        ask=unavailable,
    )
    assert isinstance(decision, Skip)
    assert decision.reason is Reason.NO_ANSWER


def test_prompt_skip_or_already_waiting_does_not_continue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    workflow = _workflow(ask=True)
    skipped = automatic.pre_run(
        workflow,
        NOW,
        can_ask=True,
        trigger_line="Schedule",
        ask=lambda *_: automatic.AskResult.SKIP,
    )
    assert isinstance(skipped, Skip)
    assert skipped.reason is Reason.SKIPPED_BY_YOU
    waiting = automatic.pre_run(
        workflow,
        NOW,
        can_ask=True,
        trigger_line="Schedule",
        ask=lambda *_: automatic.AskResult.WAITING,
    )
    assert isinstance(waiting, Quiet)


def test_running_notification_is_sent_only_after_run_started(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[Notification] = []
    monkeypatch.setattr(automatic, "_send", sent.append)
    workflow = _workflow(ask=False)
    hooks = schedule_run.ScheduleRunHooks()
    assert hooks.before_start(workflow, NO_ITEMS, NOW) == RUN
    assert not sent
    hooks.on_event(
        RunStarted("run", NOW, workflow.id, workflow.name, Trigger.SCHEDULE, 0)
    )

    [notice] = sent
    assert notice.id == f"running-{workflow.id}"
    assert notice.title == f"{workflow.name} is running"
    [button] = notice.buttons
    assert (button.label, button.action, button.target) == (
        "Stop",
        "app.stop-run",
        workflow.id,
    )
