"""Spec 007 v1 workflows retain automatic trigger settings through storage."""

import json
from pathlib import Path

import pytest

from bazzite_scheduler.storage import schema
from bazzite_scheduler.storage.workflows import WorkflowLoadError, WorkflowStore

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "workflows" / "v1"


@pytest.mark.parametrize(
    "name",
    [
        "event_battery",
        "event_all_kinds",
        "event_all_kinds_2",
        "event_empty_trigger",
        "scheduled_with_conditions",
        "folder_action_with_conditions",
    ],
)
def test_automatic_workflow_round_trips(name: str, tmp_path: Path) -> None:
    path = FIXTURES / f"{name}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    assert schema.validate(document, schema.load_packaged("workflow-v1")) is None

    store = WorkflowStore(tmp_path)
    workflow = store.load_path(path)
    store.save(workflow)
    stored = json.loads(store.path(workflow.id).read_text(encoding="utf-8"))
    assert stored["type"] == document["type"]
    assert stored["trigger"] == document["trigger"]


@pytest.mark.parametrize(
    "name",
    [
        "invalid_event_bad_percent",
        "invalid_event_empty_weekdays",
        "invalid_event_too_many_events",
        "invalid_event_too_many_conditions",
    ],
)
def test_loader_rejects_invalid_event_fields(name: str) -> None:
    with pytest.raises(WorkflowLoadError):
        WorkflowStore().load_path(FIXTURES / "invalid" / f"{name}.json")


def test_schedule_schema_rejects_old_plugged_in_switch() -> None:
    document = json.loads(
        (FIXTURES / "scheduled_daily.json").read_text(encoding="utf-8")
    )
    document["trigger"]["schedule"]["only_on_ac_power"] = True

    assert schema.validate(document, schema.load_packaged("workflow-v1")) is not None
