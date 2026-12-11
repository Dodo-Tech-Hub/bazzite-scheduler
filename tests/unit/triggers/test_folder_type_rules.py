"""Folder Action review and validation use the engine type rules."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import TriggerSettings, WorkflowType
from bazzite_scheduler.triggers import TYPE_RULES
from tests.unit.builders import make_workflow


@pytest.mark.parametrize("missing", ["folder", "enabled", "notify_on_failure"])
def test_missing_folder_settings_are_reported(missing: str) -> None:
    trigger = TriggerSettings(
        enabled=False if missing != "enabled" else None,
        notify_on_failure=True if missing != "notify_on_failure" else None,
        folder={"path": "/var/mnt/data", "settle_seconds": 5, "include_hidden": False}
        if missing != "folder"
        else None,
    )
    workflow = make_workflow(type=WorkflowType.FOLDER_ACTION, trigger=trigger)
    rules = TYPE_RULES[WorkflowType.FOLDER_ACTION]
    assert [issue.code for issue in rules.check(workflow, datetime.now(UTC))] == [
        "missing_folder"
    ]


def test_type_rules_accept_unavailable_drive_and_explain_review() -> None:
    folder = "/var/mnt/nonexistent-folder-action-test"
    assert not Path(folder).exists()
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": folder, "settle_seconds": 5, "include_hidden": False},
        ),
    )
    rules = TYPE_RULES[WorkflowType.FOLDER_ACTION]
    assert rules.check(workflow, datetime.now(UTC)) == []
    assert rules.review_line(workflow) == f"Runs when files are added to {folder}"

    bad = replace(
        workflow,
        trigger=replace(
            workflow.trigger,
            folder={
                "path": "/etc",
                "settle_seconds": 5,
                "include_hidden": False,
            },
        ),
    )
    assert [issue.code for issue in rules.check(bad, datetime.now(UTC))] == [
        "bad_folder"
    ]


def test_review_includes_shared_conditions() -> None:
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=False,
            notify_on_failure=True,
            folder={
                "path": "/var/mnt/data",
                "settle_seconds": 5,
                "include_hidden": False,
            },
            extra={"conditions": [{"kind": "plugged_in"}]},
        ),
    )
    rules = TYPE_RULES[WorkflowType.FOLDER_ACTION]
    assert rules.check(workflow, datetime.now(UTC)) == []
    assert "Only if:" in rules.review_line(workflow)
