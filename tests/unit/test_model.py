import dataclasses
from datetime import datetime

import pytest

from bazzite_scheduler.engine import model
from bazzite_scheduler.engine.model import (
    ActionOutcome,
    ItemList,
    Kind,
    LogLevel,
    Reason,
    RunResult,
    Trigger,
    Trust,
    WorkflowType,
)
from tests.unit.builders import make_action, make_workflow


def test_item_list_of_and_empty() -> None:
    items = ItemList.of(Kind.TEXT, ["a", "b"])
    assert items.kind is Kind.TEXT
    assert items.values == ("a", "b")
    empty = ItemList.empty()
    assert empty.kind is Kind.ANY
    assert empty.values == ()


def test_item_list_is_frozen() -> None:
    items = ItemList.of(Kind.TEXT, ["a"])
    with pytest.raises(dataclasses.FrozenInstanceError):
        items.kind = Kind.FILE  # type: ignore[misc]


def test_workflow_collections_are_tuples() -> None:
    workflow = make_workflow(actions=[make_action()])
    assert isinstance(workflow.actions, tuple)
    assert isinstance(workflow.variables, tuple)


def test_action_settings_are_read_only() -> None:
    action = make_action(settings={"text": "hi"})
    assert action.settings["text"] == "hi"
    with pytest.raises(TypeError):
        action.settings["text"] = "changed"  # type: ignore[index]


def test_action_settings_do_not_alias_the_input() -> None:
    source = {"text": "hi"}
    action = make_action(settings=source)
    source["text"] = "changed"
    assert action.settings["text"] == "hi"


def test_enum_spellings() -> None:
    assert [k.value for k in Kind] == ["text", "file", "url", "any"]
    assert [t.value for t in WorkflowType] == [
        "manual",
        "scheduled",
        "event",
        "folder_action",
        "quick_action",
        "application",
    ]
    assert [t.value for t in Trust] == ["trusted", "untrusted"]
    assert [t.value for t in Trigger] == [
        "Editor",
        "Command line",
        "Schedule",
        "Event",
        "Folder change",
        "Quick Action (Dolphin)",
        "Quick Action (Files)",
        "Application",
    ]
    assert [r.value for r in RunResult] == [
        "succeeded",
        "failed",
        "stopped",
        "skipped",
    ]
    assert {r.value for r in Reason} == {
        "action_failed",
        "timed_out",
        "not_valid",
        "nobody_can_answer",
        "needs_review",
        "cannot_load",
        "interrupted",
        "nothing_selected",
        "input_not_accepted",
        "already_running",
        "conditions_not_met",
        "skipped_by_you",
        "no_answer",
        "loop_guard",
    }
    assert [o.value for o in ActionOutcome] == [
        "succeeded",
        "failed",
        "skipped",
        "not_run",
    ]
    assert [lv.value for lv in LogLevel] == ["info", "warning", "error"]


def test_time_round_trip_keeps_milliseconds() -> None:
    moment = datetime.fromisoformat("2026-12-04T10:30:00.123+01:00")
    text = model.format_time(moment)
    assert text == "2026-12-04T10:30:00.123+01:00"
    assert model.parse_time(text) == moment
