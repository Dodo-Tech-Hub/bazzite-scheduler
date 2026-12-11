"""Folder path and service units match their systemd contracts."""

from dataclasses import replace

import pytest

from bazzite_scheduler.engine.model import TriggerSettings, Workflow, WorkflowType
from bazzite_scheduler.triggers.units import folder_unit_names, render
from tests.unit.triggers.test_unit_names import ID, PREFIX
from tests.unit.triggers.test_units_render import FIXTURES


def workflow(path: str = "/var/mnt/data/a b%c") -> Workflow:
    return Workflow(
        ID,
        "Test workflow",
        type=WorkflowType.FOLDER_ACTION,
        trigger=TriggerSettings(
            enabled=True,
            notify_on_failure=True,
            folder={"path": path, "settle_seconds": 5, "include_hidden": False},
        ),
    )


def test_folder_unit_goldens() -> None:
    service, activator = folder_unit_names(ID)
    assert (service, activator) == (f"{PREFIX}.service", f"{PREFIX}.path")
    assert render(workflow(), None) == {
        service: (FIXTURES / "folder_action.service").read_text(),
        activator: (FIXTURES / "folder_action.path").read_text(),
    }


@pytest.mark.parametrize("path", ["/etc", "/var/mnt/data/bad\npath", "Downloads"])
def test_invalid_folder_paths_are_refused(path: str) -> None:
    with pytest.raises(ValueError):
        render(workflow(path), None)


def test_invalid_workflow_id_is_refused() -> None:
    with pytest.raises(ValueError, match="Invalid workflow ID"):
        render(replace(workflow(), id="not-a-uuid"), None)
