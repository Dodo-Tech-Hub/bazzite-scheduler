"""Plug-in points that the trigger features fill (research R20): hooks, type rules, and sync.

Each trigger family registers its own pieces here: a hooks factory per recorded trigger in `TRIGGER_HOOKS`,
a `TypeRules` per workflow type in `TYPE_RULES`, and its `sync` function in `SYNCS`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from bazzite_scheduler.engine.checks import Issue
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


def _sync_schedules(workflows: Sequence[Workflow], only: str | None) -> SyncReport:
    from bazzite_scheduler.triggers.unit_sync import sync

    return sync(workflows, only)


def _schedule_hooks(*, can_ask: bool = True) -> TriggerHooks:
    from bazzite_scheduler.triggers.schedule_run import ScheduleRunHooks

    return ScheduleRunHooks(can_ask=can_ask)


def _event_hooks(token: str, *, can_ask: bool = True) -> TriggerHooks:
    from bazzite_scheduler.triggers.event_run import EventRunHooks

    return EventRunHooks(token, can_ask=can_ask)


def _check_schedule(workflow: Workflow, now: datetime) -> list[Issue]:
    from bazzite_scheduler.triggers.schedule import check_workflow

    return check_workflow(workflow)


def _schedule_review(workflow: Workflow) -> str:
    from bazzite_scheduler.triggers.schedule import review_line

    return review_line(workflow)


def _check_event(workflow: Workflow, now: datetime) -> list[Issue]:
    from bazzite_scheduler.triggers.event_model import check
    from bazzite_scheduler.triggers.probes import capabilities

    return check(workflow, capabilities())


def _event_review(workflow: Workflow) -> str:
    from bazzite_scheduler.triggers.event_model import review_lines

    return "\n".join(review_lines(workflow))


def _folder_hooks(*, can_ask: bool = True) -> TriggerHooks:
    from bazzite_scheduler.triggers.folder_run import FolderRunHooks

    return FolderRunHooks(can_ask=can_ask)


def _check_folder(workflow: Workflow, now: datetime) -> list[Issue]:
    from bazzite_scheduler.triggers.folder import folder_issues

    return folder_issues(workflow, now)


def _folder_review(workflow: Workflow) -> str:
    from bazzite_scheduler.triggers.folder import review_line

    return review_line(workflow)


# A factory per trigger, called once per process; the Event factory takes the `--event` token.
TRIGGER_HOOKS: dict[Trigger, Callable[..., TriggerHooks]] = {
    Trigger.SCHEDULE: _schedule_hooks,
    Trigger.EVENT: _event_hooks,
    Trigger.FOLDER_CHANGE: _folder_hooks,
}


def _desktop_review(workflow: Workflow) -> str:
    from bazzite_scheduler.triggers.desktop_entries import review_line

    return review_line(workflow)


def _check_desktop(_workflow: Workflow, _now: datetime) -> list[Issue]:
    return []


TYPE_RULES: dict[WorkflowType, TypeRules] = {
    WorkflowType.SCHEDULED: TypeRules(_check_schedule, _schedule_review),
    WorkflowType.EVENT: TypeRules(_check_event, _event_review),
    WorkflowType.FOLDER_ACTION: TypeRules(_check_folder, _folder_review),
    WorkflowType.QUICK_ACTION: TypeRules(_check_desktop, _desktop_review),
    WorkflowType.APPLICATION: TypeRules(_check_desktop, _desktop_review),
}


def _sync_desktop(workflows: Sequence[Workflow], only: str | None) -> SyncReport:
    from bazzite_scheduler.triggers.desktop_sync import sync

    return sync(workflows, only)


SYNCS: list[SyncFunction] = [_sync_schedules, _sync_desktop]


def sync_all(
    workflows: Sequence[Workflow], only: str | None = None
) -> list[SyncProblem]:
    """Reconcile every trigger family (units, entries) with the workflows; all problems joined."""
    problems: list[SyncProblem] = []
    for sync in SYNCS:
        problems.extend(sync(workflows, only).problems)
    return problems
