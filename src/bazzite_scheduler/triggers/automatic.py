"""Checks shared by automatic and explicitly condition-checked runs."""

import secrets
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import datetime
from enum import StrEnum

from bazzite_scheduler.engine.hooks import Fail, Quiet, Skip
from bazzite_scheduler.engine.model import Reason, Workflow
from bazzite_scheduler.engine.notifications import (
    Notification,
    NotificationButton,
    command,
)
from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.active import RunLock
from bazzite_scheduler.storage.event_state import EventStateStore
from bazzite_scheduler.triggers import conditions, probes
from bazzite_scheduler.triggers.event_model import parse_options


class AskResult(StrEnum):
    RUN = "run"
    SKIP = "skip"
    NO_ANSWER = "no_answer"
    WAITING = "waiting"


def _send(notification: Notification) -> bool:
    try:
        return bridge.run(replace(command(notification), timeout=5)).exit_status == 0
    except bridge.HostError:
        return False


def ask_by_notification(
    workflow: Workflow,
    trigger_line: str,
    *,
    wait_s: float = 120.0,
    state: EventStateStore | None = None,
    send: Callable[[Notification], bool] = _send,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> AskResult:
    state = state if state is not None else EventStateStore()
    token = secrets.token_hex(16)
    try:
        lock = RunLock(workflow.id, root=state.root / "asks" / "locks")
        if not lock.acquire(token, ""):
            return AskResult.WAITING
    except OSError:
        return AskResult.NO_ANSWER

    try:
        state.write_waiting(workflow.id, token)
        notice = Notification(
            f"ask-{workflow.id}",
            f"{workflow.name}: run now?",
            trigger_line,
            buttons=(
                NotificationButton("Run", "app.answer-run", f"{token}/run"),
                NotificationButton("Skip", "app.answer-run", f"{token}/skip"),
            ),
        )
        if not send(notice):
            return AskResult.NO_ANSWER
        deadline = monotonic() + wait_s
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return AskResult.NO_ANSWER
            if answer := state.read_answer(token):
                return AskResult(answer)
            sleep(min(1.0, remaining))
    except OSError:
        return AskResult.NO_ANSWER
    finally:
        # ponytail: stale ask notification, add a withdraw call to the notify command if users report confusion.
        with suppress(OSError):
            state.delete_waiting(workflow.id)
        with suppress(OSError):
            state.delete_answer(token)
        with suppress(OSError):
            lock.release()


def notify_run_started(workflow: Workflow, trigger_line: str) -> None:
    if workflow.trigger.extra.get("notify_when_run") is True:
        _send(
            Notification(
                f"running-{workflow.id}",
                f"{workflow.name} is running",
                trigger_line,
                buttons=(NotificationButton("Stop", "app.stop-run", workflow.id),),
            )
        )


def pre_run(
    workflow: Workflow,
    now: datetime,
    *,
    can_ask: bool,
    trigger_line: str,
    ask: Callable[[Workflow, str], AskResult] = ask_by_notification,
) -> Skip | Fail | Quiet | None:
    if decision := check_conditions(workflow, now):
        return decision
    if workflow.trigger.extra.get("ask_before_running") is True:
        answer = (
            ask(workflow, trigger_line)
            if can_ask and probes.session_kind() != "gaming"
            else AskResult.NO_ANSWER
        )
        if answer is AskResult.WAITING:
            return Quiet(f'"{workflow.name}" is waiting for your answer.')
        if answer is AskResult.SKIP:
            return Skip(Reason.SKIPPED_BY_YOU, f'"{workflow.name}" was skipped by you.')
        if answer is AskResult.NO_ANSWER:
            return Skip(Reason.NO_ANSWER, f'"{workflow.name}" was skipped: no answer.')
    return None


def check_conditions(workflow: Workflow, now: datetime) -> Skip | Fail | None:
    try:
        options = parse_options(workflow.trigger.extra)
    except KeyError, TypeError, ValueError:
        return Fail(Reason.NOT_VALID, "This workflow has invalid run conditions.")
    if not options.conditions:
        return None
    failures = conditions.evaluate(
        options.conditions, conditions.Probe(now, probes.capabilities())
    )
    if not failures:
        return None
    return Skip(Reason.CONDITIONS_NOT_MET, "Conditions not met: " + ", ".join(failures))
