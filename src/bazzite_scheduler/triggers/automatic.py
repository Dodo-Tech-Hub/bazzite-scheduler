"""Checks shared by automatic and explicitly condition-checked runs."""

from datetime import datetime

from bazzite_scheduler.engine.hooks import Fail, Skip
from bazzite_scheduler.engine.model import Reason, Workflow
from bazzite_scheduler.triggers import conditions, probes
from bazzite_scheduler.triggers.event_model import parse_options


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
