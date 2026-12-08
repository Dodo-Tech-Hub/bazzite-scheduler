"""Small builders for model objects used across the tests."""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from bazzite_scheduler.engine.model import (
    Action,
    ItemList,
    RunRecord,
    Trigger,
    Variable,
    Workflow,
)

STAMP = "2026-12-04T10:00:00.000+01:00"
START = datetime(2026, 12, 4, 10, 30, 0, 123000, tzinfo=timezone(timedelta(hours=1)))


def new_id() -> str:
    return str(uuid.uuid4())


def make_action(
    definition: str = "test.emit-text",
    settings: Mapping[str, Any] | None = None,
    **overrides: Any,
) -> Action:
    values: dict[str, Any] = {
        "id": new_id(),
        "definition": definition,
        "definition_version": 1,
        "settings": settings if settings is not None else {},
    }
    values.update(overrides)
    return Action(**values)


def emit_text(text: str, **overrides: Any) -> Action:
    return make_action("test.emit-text", {"text": text}, **overrides)


def make_workflow(
    actions: tuple[Action, ...] | list[Action] = (),
    variables: tuple[Variable, ...] | list[Variable] = (),
    **overrides: Any,
) -> Workflow:
    values: dict[str, Any] = {
        "id": new_id(),
        "name": "Test workflow",
        "actions": tuple(actions),
        "variables": tuple(variables),
        "created": STAMP,
        "modified": STAMP,
    }
    values.update(overrides)
    return Workflow(**values)


def make_record(workflow_id: str, **overrides: Any) -> RunRecord:
    values: dict[str, Any] = {
        "run_id": new_id(),
        "workflow_id": workflow_id,
        "workflow_name": "Test workflow",
        "trigger": Trigger.COMMAND_LINE,
        "started": START,
        "ended": None,
        "result": None,
        "reason": None,
        "message": None,
        "timeout_seconds": 3600,
        "input": ItemList.empty(),
        "actions": (),
        "log": (),
    }
    values.update(overrides)
    return RunRecord(**values)


def at(seconds: int) -> datetime:
    """A start time `seconds` after the base start, in UTC."""
    return START.astimezone(UTC) + timedelta(seconds=seconds)
