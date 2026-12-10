import json
from datetime import UTC, datetime

import pytest

from bazzite_scheduler.cli.main import main
from bazzite_scheduler.engine.model import Workflow, WorkflowType
from bazzite_scheduler.host.bridge import HostUnreachable
from bazzite_scheduler.storage import paths
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import unit_sync
from tests.unit.triggers.test_unit_names import ID


@pytest.mark.parametrize("in_sync", [True, False])
@pytest.mark.parametrize("as_json", [True, False])
def test_status(
    in_sync: bool,
    as_json: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    workflow = Workflow(ID, "Back up saves", type=WorkflowType.SCHEDULED)
    WorkflowStore().save(workflow)
    state = (
        unit_sync.ScheduleState.ACTIVE
        if in_sync
        else unit_sync.ScheduleState.NEEDS_REPAIR
    )
    problems = () if in_sync else ("timer_missing",)
    orphans = [] if in_sync else ["bazzite-scheduler-orphan.timer"]
    moment = datetime(2026, 12, 5, 1, tzinfo=UTC)

    def status(
        workflows: list[Workflow],
    ) -> unit_sync.StatusReport:
        assert [workflow.id for workflow in workflows] == [ID]
        return unit_sync.StatusReport(
            [unit_sync.WorkflowStatus(ID, state, moment, None, problems)], orphans
        )

    monkeypatch.setattr(unit_sync, "status_report", status)
    args = ["schedules", "status", "--json"] if as_json else ["schedules", "status"]
    assert main(args) == (0 if in_sync else 1)
    output = capsys.readouterr()
    local_time = moment.astimezone().isoformat(timespec="milliseconds")
    if as_json:
        assert json.loads(output.out) == {
            "in_sync": in_sync,
            "workflows": [
                {
                    "id": ID,
                    "name": workflow.name,
                    "state": state.value,
                    "next": local_time,
                    "last": None,
                    "problems": list(problems),
                }
            ],
            "orphans": orphans,
        }
    else:
        label = "active" if in_sync else "needs-repair: timer_missing"
        expected = [f"{ID}\t{workflow.name}\t{label}\t{local_time}"]
        assert output.out.splitlines() == expected + [
            f"{name}\tno workflow" for name in orphans
        ]
    assert output.err == ""


def test_status_host_failure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unreachable(workflows: list[Workflow]) -> None:
        raise HostUnreachable("offline")

    monkeypatch.setattr(unit_sync, "status_report", unreachable)
    assert main(["schedules", "status"]) == 3
    assert "cannot reach the host system" in capsys.readouterr().err


def test_status_unreachable_unit_folder(capsys: pytest.CaptureFixture[str]) -> None:
    unit_dir = paths.systemd_user_unit_dir()
    unit_dir.parent.mkdir(parents=True)
    unit_dir.touch()
    assert main(["schedules", "status"]) == 3
    assert "Not a unit directory" in capsys.readouterr().err
