import json

import pytest

from bazzite_scheduler.cli.main import main
from bazzite_scheduler.engine.model import Workflow, WorkflowType
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import SyncProblem, unit_sync
from tests.unit.triggers.test_unit_names import ID, PREFIX


def test_sync_plain(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    WorkflowStore().save(Workflow(ID, "Back up saves", type=WorkflowType.SCHEDULED))
    change = unit_sync.UnitChange(ID, f"{PREFIX}.timer", "written")
    monkeypatch.setattr(
        unit_sync,
        "sync",
        lambda workflows: unit_sync.ScheduleSyncReport(unit_changes=(change,)),
    )
    assert main(["schedules", "sync"]) == 0
    assert (
        capsys.readouterr().out == 'Updated "Back up saves".\nSchedules are in order.\n'
    )
    monkeypatch.setattr(
        unit_sync, "sync", lambda workflows: unit_sync.ScheduleSyncReport()
    )
    assert main(["schedules", "sync"]) == 0
    assert capsys.readouterr().out == "Nothing to repair.\n"


@pytest.mark.parametrize("failed", [True, False])
def test_sync_json(
    failed: bool, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    timer = f"{PREFIX}.timer"
    change = unit_sync.UnitChange(ID, timer, "written")
    errors = (SyncProblem(ID, timer, "offline"),) if failed else ()
    monkeypatch.setattr(
        unit_sync,
        "sync",
        lambda workflows: unit_sync.ScheduleSyncReport(
            problems=errors, unit_changes=(change,)
        ),
    )
    assert main(["schedules", "sync", "--json"]) == (1 if failed else 0)
    assert json.loads(capsys.readouterr().out) == {
        "changes": [{"workflow_id": ID, "unit": timer, "action": "written"}],
        "errors": [{"workflow_id": ID, "target": timer, "message": "offline"}]
        if failed
        else [],
    }
