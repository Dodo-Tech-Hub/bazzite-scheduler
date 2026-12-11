"""Folder Action workflow and state files follow the shipped schemas."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Reason, RunResult, WorkflowType
from bazzite_scheduler.storage.runs import record_from_dict
from bazzite_scheduler.storage.schema import load_packaged, validate
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import TYPE_RULES

FIXTURES = Path("tests/fixtures")


@pytest.mark.parametrize(
    ("suffix", "codes"),
    [("", []), ("_no_folder", ["missing_folder"]), ("_bad_folder", ["bad_folder"])],
)
def test_workflow_fixture(suffix: str, codes: list[str]) -> None:
    path = FIXTURES / "workflows/v1" / f"folder_action{suffix}.json"
    workflow = WorkflowStore().load_path(path)
    assert workflow.type is WorkflowType.FOLDER_ACTION
    rules = TYPE_RULES[workflow.type]
    assert [issue.code for issue in rules.check(workflow, datetime.now(UTC))] == codes


def test_loop_guard_record_fixture() -> None:
    data = json.loads((FIXTURES / "runs/v1/loop_guard.json").read_text())
    assert validate(data, load_packaged("run-record-v1")) is None
    record = record_from_dict(data)
    assert record.reason is Reason.LOOP_GUARD
    assert record.result is RunResult.SKIPPED


def test_pending_state_follows_the_shipped_schema() -> None:
    state = {
        "schema_version": 1,
        "folder": "/var/mnt/data",
        "include_hidden": False,
        "mount_point": None,
        "names": None,
        "recent_runs": [],
    }
    assert validate(state, load_packaged("folder-state-v1")) is None
