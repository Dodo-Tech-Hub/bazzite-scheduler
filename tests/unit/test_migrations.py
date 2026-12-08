"""Schema migrations with a test-only step (FR-005, FR-006, research R8)."""

import json
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.storage import migrations, schema
from bazzite_scheduler.storage.workflows import WorkflowStore, workflow_to_dict
from tests.integration.support import FIXTURES


def test_shipped_state() -> None:
    assert migrations.CURRENT_VERSION == 1
    assert migrations.STEPS == {}


@pytest.fixture
def version_two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fake version 2 that differs from version 1 only by its version number."""
    folder = tmp_path / "schemas"
    folder.mkdir()
    one = schema.load_packaged("workflow-v1")
    (folder / "workflow-v1.schema.json").write_text(json.dumps(one))
    two = json.loads(json.dumps(one))
    two["properties"]["schema_version"] = {"const": 2}
    (folder / "workflow-v2.schema.json").write_text(json.dumps(two))

    def step(data: dict[str, Any]) -> dict[str, Any]:
        return {**data, "schema_version": 2}

    monkeypatch.setattr(migrations, "CURRENT_VERSION", 2)
    monkeypatch.setattr(migrations, "STEPS", {1: step})
    monkeypatch.setattr(migrations, "SCHEMA_FOLDER", folder)
    return folder


def install(version: str = "emit-a-b.json") -> tuple[str, Path]:
    data = json.loads((FIXTURES / "v1" / version).read_text())
    store = WorkflowStore()
    path = store.path(data["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))
    return data["id"], path


def test_an_older_file_migrates_in_memory_only(version_two: Path) -> None:
    workflow_id, path = install()
    before = path.read_bytes()
    workflow = WorkflowStore().load(workflow_id)
    assert workflow.schema_version == 2 and workflow.loaded_from_version == 1
    assert [a.settings["text"] for a in workflow.actions] == ["a\nb"]
    assert path.read_bytes() == before


def test_first_save_keeps_a_backup_once_then_writes_the_current_version(
    version_two: Path,
) -> None:
    workflow_id, path = install()
    original = path.read_bytes()
    store = WorkflowStore()
    store.save(store.load(workflow_id))
    backup = path.with_name(f"{workflow_id}.json.v1.bak")
    assert backup.read_bytes() == original
    assert json.loads(path.read_text())["schema_version"] == 2
    store.save(store.load(workflow_id))  # a later save must not overwrite the backup
    assert backup.read_bytes() == original


def test_no_backup_without_a_migration() -> None:
    workflow_id, path = install()
    store = WorkflowStore()
    store.save(store.load(workflow_id))
    assert list(path.parent.glob("*.bak")) == []


def test_steps_run_in_order(version_two: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = version_two
    three = json.loads((folder / "workflow-v2.schema.json").read_text())
    three["properties"]["schema_version"] = {"const": 3}
    (folder / "workflow-v3.schema.json").write_text(json.dumps(three))
    order: list[int] = []

    def one_to_two(data: dict[str, Any]) -> dict[str, Any]:
        order.append(1)
        return {**data, "schema_version": 2}

    def two_to_three(data: dict[str, Any]) -> dict[str, Any]:
        order.append(2)
        return {**data, "schema_version": 3}

    monkeypatch.setattr(migrations, "CURRENT_VERSION", 3)
    monkeypatch.setattr(migrations, "STEPS", {1: one_to_two, 2: two_to_three})
    workflow_id, _ = install()
    workflow = WorkflowStore().load(workflow_id)
    assert order == [1, 2] and workflow.schema_version == 3
    assert workflow_to_dict(workflow)["schema_version"] == 3


def test_a_file_of_the_current_version_skips_the_steps(version_two: Path) -> None:
    called: list[int] = []
    migrations.STEPS[1] = lambda d: called.append(1) or d  # type: ignore[func-returns-value]
    workflow_id, path = install()
    data = json.loads(path.read_text())
    data.update(schema_version=2)
    path.write_text(json.dumps(data))
    WorkflowStore().load(workflow_id)
    assert called == []
