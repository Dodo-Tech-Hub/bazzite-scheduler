"""Scheduled workflow validation uses the same plugin for the editor and CLI."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from bazzite_scheduler.engine.checks import IssueCode
from bazzite_scheduler.engine.model import WorkflowType
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import TYPE_RULES

FIXTURES = Path("tests/fixtures/workflows/v1")
NOW = datetime(2026, 12, 10, tzinfo=UTC)


def test_type_rules_allow_the_valid_schedule_and_flag_missing_and_unused_fields() -> (
    None
):
    rules = TYPE_RULES[WorkflowType.SCHEDULED]
    daily = WorkflowStore().load_path(FIXTURES / "scheduled_daily.json")
    empty = WorkflowStore().load_path(FIXTURES / "scheduled_empty_trigger.json")
    assert rules.check(daily, NOW) == []
    assert rules.review_line(daily) == "Every day at 08:00"
    assert rules.check(empty, NOW)[0].code is IssueCode.MISSING_SCHEDULE

    schedule = {**(daily.trigger.schedule or {}), "interval": 5}
    bad = replace(daily, trigger=replace(daily.trigger, schedule=schedule))
    assert rules.check(bad, NOW)[0].code is IssueCode.BAD_SCHEDULE
