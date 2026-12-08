"""Refusal rules when loading a workflow file (FR-004, FR-007, FR-009)."""

import json
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.engine.checks import IssueCode, check
from bazzite_scheduler.storage.workflows import WorkflowLoadError, WorkflowStore
from tests.integration.support import FIXTURES
from tests.unit.fake_actions import make_registry


def good() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / "v1" / "emit-a-b.json").read_text())
    return data


def write(tmp_path: Path, data: dict[str, Any] | str) -> Path:
    path = tmp_path / "file.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def refuse(
    tmp_path: Path, data: dict[str, Any] | str
) -> tuple[WorkflowLoadError, bytes]:
    path = write(tmp_path, data)
    before = path.read_bytes()
    with pytest.raises(WorkflowLoadError) as caught:
        WorkflowStore().load_path(path)
    assert path.read_bytes() == before  # a refused file is never touched
    return caught.value, before


def test_not_json_names_line_and_column(tmp_path: Path) -> None:
    error, _ = refuse(tmp_path, '{\n  "a": 1\n  "b": 2\n}')
    assert str(error).startswith("This workflow file is not valid: Line 3, column 3:")


def test_unknown_field(tmp_path: Path) -> None:
    data = good()
    data["colour"] = "red"
    error, _ = refuse(tmp_path, data)
    assert "colour" in str(error)


def test_wrong_type(tmp_path: Path) -> None:
    data = good()
    data["name"] = 5
    error, _ = refuse(tmp_path, data)
    assert str(error) == "This workflow file is not valid: name: expected a string."


@pytest.mark.parametrize(
    "value", ["not-a-uuid", "6F1C2A8E-3B4D-4C5E-9F00-112233445566", 5]
)
def test_bad_id(tmp_path: Path, value: object) -> None:
    data = good()
    data["id"] = value
    refuse(tmp_path, data)


@pytest.mark.parametrize("name", ["", "x" * 201])
def test_name_length(tmp_path: Path, name: str) -> None:
    data = good()
    data["name"] = name
    refuse(tmp_path, data)


@pytest.mark.parametrize("seconds", [0, -1, 86401, 1.5, "60"])
def test_timeout_range(tmp_path: Path, seconds: object) -> None:
    data = good()
    data["timeout_seconds"] = seconds
    refuse(tmp_path, data)


def test_newer_schema_version(tmp_path: Path) -> None:
    data = good()
    data["schema_version"] = 2
    error, _ = refuse(tmp_path, data)
    assert (
        str(error) == "This workflow was made by a newer version of Bazzite Scheduler."
    )
    assert error.problem == "made by a newer version"


@pytest.mark.parametrize("version", [0, -1, "1", None])
def test_bad_schema_version(tmp_path: Path, version: object) -> None:
    data = good()
    data["schema_version"] = version
    refuse(tmp_path, data)


def test_a_valid_file_loads_and_an_unknown_action_is_reported(tmp_path: Path) -> None:
    path = write(tmp_path, good())
    workflow = WorkflowStore().load_path(path)
    issues = check(workflow, make_registry())
    assert [i.code for i in issues] == [IssueCode.UNKNOWN_ACTION]
    assert issues[0].blocks_run
