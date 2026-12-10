"""Checks shared by automatic and explicitly condition-checked runs."""

from collections.abc import Callable
from datetime import datetime
from enum import StrEnum

from bazzite_scheduler.engine.hooks import Fail, Skip, StartDecision
from bazzite_scheduler.engine.model import Reason, Workflow
from bazzite_scheduler.triggers import conditions, probes
from bazzite_scheduler.triggers.event_model import parse_options


class AskResult(StrEnum):
    RUN = "run"
    SKIP = "skip"
    NO_ANSWER = "no_answer"


def _ask_unavailable(workflow: Workflow, trigger_line: str) -> AskResult:
    # ponytail: US7 connects this to the notification and answer file.
    return AskResult.NO_ANSWER


def pre_run(
    workflow: Workflow,
    now: datetime,
    *,
    can_ask: bool,
    trigger_line: str,
    ask: Callable[[Workflow, str], AskResult] = _ask_unavailable,
) -> StartDecision | None:
    if decision := check_conditions(workflow, now):
        return decision
    if workflow.trigger.extra.get("ask_before_running") is True:
        answer = (
            ask(workflow, trigger_line)
            if can_ask and probes.session_kind() != "gaming"
            else AskResult.NO_ANSWER
        )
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
