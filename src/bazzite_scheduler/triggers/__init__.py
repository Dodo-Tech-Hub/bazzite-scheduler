"""Plug-in points that the trigger features fill (research R20): hooks, type rules, and sync.

Each trigger family registers its own pieces here: a hooks factory per recorded trigger in `TRIGGER_HOOKS`,
a `TypeRules` per workflow type in `TYPE_RULES`, and its `sync` function in `SYNCS`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from bazzite_scheduler.engine.hooks import TriggerHooks, TypeRules
from bazzite_scheduler.engine.model import Trigger, Workflow, WorkflowType


@dataclass(frozen=True)
class SyncProblem:
    workflow_id: str | None
    target: str  # a unit name or an entry place
    message: str


@dataclass(frozen=True)
class SyncReport:
    changes: tuple[str, ...] = ()
    problems: tuple[SyncProblem, ...] = ()


SyncFunction = Callable[[Sequence[Workflow], str | None], SyncReport]

# A factory per trigger, called once per process; the Event factory takes the `--event` token.
TRIGGER_HOOKS: dict[Trigger, Callable[..., TriggerHooks]] = {}
TYPE_RULES: dict[WorkflowType, TypeRules] = {}
SYNCS: list[SyncFunction] = []


def sync_all(
    workflows: Sequence[Workflow], only: str | None = None
) -> list[SyncProblem]:
    """Reconcile every trigger family (units, entries) with the workflows; all problems joined."""
    problems: list[SyncProblem] = []
    for sync in SYNCS:
        problems.extend(sync(workflows, only).problems)
    return problems
