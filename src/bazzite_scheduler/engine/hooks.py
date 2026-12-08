"""Trigger plug-in points: per-type rules (research R20). The start hooks join them with the trigger features."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from bazzite_scheduler.engine.checks import Issue
from bazzite_scheduler.engine.model import Workflow


@dataclass(frozen=True)
class TypeRules:
    """What a workflow type adds: extra checks, and the trigger line of the review summary."""

    check: Callable[[Workflow, datetime], list[Issue]]
    review_line: Callable[[Workflow], str]
