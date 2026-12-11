"""Folder watch diagnostics distinguish broken watches from missing folders."""

import json
from pathlib import Path

import pytest

from bazzite_scheduler.cli.main import main
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import systemd, unit_sync
from bazzite_scheduler.triggers.units import folder_unit_names
from tests.unit.triggers.test_folder_units_render import workflow
from tests.unit.triggers.test_unit_sync import Host


def test_available_folder_reports_missing_and_inactive_paths(
    unit_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path.home() / "incoming"
    folder.mkdir()
    configured = workflow(str(folder))
    host = Host(monkeypatch)
    service, path = folder_unit_names(configured.id)
    rows, orphans = unit_sync.status([configured])
    assert rows[0].state is unit_sync.ScheduleState.NEEDS_REPAIR
    assert "path_missing" in rows[0].problems
    assert orphans == []

    assert not unit_sync.sync([configured]).problems
    rows, orphans = unit_sync.status([configured])
    assert rows[0].state is unit_sync.ScheduleState.WATCHING
    assert not rows[0].problems
    assert not orphans

    monkeypatch.setattr(systemd, "show", lambda _: {path: {"ActiveState": "failed"}})
    rows, _ = unit_sync.status([configured])
    assert rows[0].state is unit_sync.ScheduleState.NEEDS_REPAIR
    assert rows[0].problems == ("path_not_active",)

    host.calls.clear()
    assert not unit_sync.sync([configured]).problems
    assert host.writes() == [("reset_failed", [service, path]), ("enable", path, True)]
    assert (unit_dir / path).exists()


def test_unavailable_folders_do_not_need_repair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    Host(monkeypatch)
    folder = Path.home() / "missing"
    configured = workflow(str(folder))
    [row], orphans = unit_sync.status([configured])
    assert row.state is unit_sync.ScheduleState.NOT_AVAILABLE
    assert row.reason == str(folder)
    assert not row.problems
    assert not orphans


def test_cli_reports_unavailable_folder_without_a_failure_status(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Host(monkeypatch)
    folder = Path.home() / "unplugged"
    WorkflowStore().save(workflow(str(folder)))

    assert main(["schedules", "status", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["in_sync"] is True
    [row] = payload["workflows"]
    assert row["state"] == "not_available"
    assert row["reason"] == str(folder)
    assert row["problems"] == []

    assert main(["schedules", "status"]) == 0
    assert f"not-available: {folder}" in capsys.readouterr().out
