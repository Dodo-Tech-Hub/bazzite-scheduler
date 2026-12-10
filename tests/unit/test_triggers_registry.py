"""The trigger plug-in points (research R20)."""

from collections.abc import Sequence
from datetime import datetime

import pytest

from bazzite_scheduler import triggers
from bazzite_scheduler.engine.checks import Issue, IssueCode, check
from bazzite_scheduler.engine.hooks import TypeRules
from bazzite_scheduler.engine.model import Trigger, Workflow, WorkflowType
from bazzite_scheduler.engine.review import review_summary
from bazzite_scheduler.triggers import SyncProblem, SyncReport, sync_all
from tests.unit.builders import make_workflow
from tests.unit.fake_actions import make_registry


def test_schedule_family_is_registered() -> None:
    assert Trigger.SCHEDULE in triggers.TRIGGER_HOOKS
    assert WorkflowType.SCHEDULED in triggers.TYPE_RULES
    assert len(triggers.SYNCS) == 1


def test_sync_all_with_no_family_calls_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(triggers, "SYNCS", [])
    assert sync_all([make_workflow()], only=None) == []


def test_registered_syncs_are_called_with_only_and_problems_are_joined(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, str | None]] = []

    def first(workflows: Sequence[Workflow], only: str | None) -> SyncReport:
        calls.append((len(workflows), only))
        return SyncReport(("a",), (SyncProblem("w1", "unit.timer", "Not owned."),))

    def second(workflows: Sequence[Workflow], only: str | None) -> SyncReport:
        calls.append((len(workflows), only))
        return SyncReport(problems=(SyncProblem(None, "entry", "Locked."),))

    monkeypatch.setattr(triggers, "SYNCS", [first, second])
    problems = sync_all([make_workflow()], only="w1")
    assert calls == [(1, "w1"), (1, "w1")]
    assert problems == [
        SyncProblem("w1", "unit.timer", "Not owned."),
        SyncProblem(None, "entry", "Locked."),
    ]


def test_shapes() -> None:
    assert SyncReport() == SyncReport((), ())
    problem = SyncProblem("w", "target", "message")
    assert (problem.workflow_id, problem.target, problem.message) == (
        "w",
        "target",
        "message",
    )


def test_type_rules_reach_check_and_review() -> None:
    issue = Issue(IssueCode.ACTION_PROBLEM, "No schedule.")
    rules = {
        WorkflowType.SCHEDULED: TypeRules(
            check=lambda workflow, now: [issue],
            review_line=lambda workflow: "Every day.",
        )
    }
    workflow = make_workflow(type=WorkflowType.SCHEDULED)
    registry = make_registry()
    assert check(workflow, registry) == []
    assert check(workflow, registry, rules) == [issue]
    assert check(make_workflow(), registry, rules) == []  # another type
    assert review_summary(workflow, registry, rules).trigger_line == "Every day."
    seen: list[datetime] = []

    def probing(workflow: Workflow, now: datetime) -> list[Issue]:
        seen.append(now)
        return []

    probe = {WorkflowType.SCHEDULED: TypeRules(check=probing, review_line=lambda w: "")}
    check(workflow, registry, probe)
    assert seen and seen[0].tzinfo is not None
