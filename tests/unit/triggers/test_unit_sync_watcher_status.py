"""Watcher diagnostics report shared unit problems and restart state."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.cli.main import main
from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage.owned_files import WATCHER_UNIT
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import probes, systemd, unit_sync, units
from tests.unit.triggers.test_unit_sync import Host

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")
STARTED = datetime(2026, 12, 10, 10, tzinfo=UTC)


@pytest.fixture
def event_workflow(monkeypatch: pytest.MonkeyPatch) -> Workflow:
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(True, False, False, False, "none", "desktop"),
    )
    return WorkflowStore().load_path(FIXTURE)


@pytest.mark.parametrize(
    ("installed", "active", "problem"),
    [
        (None, False, "watcher_missing"),
        ("stale", True, "watcher_out_of_date"),
        ("current", False, "watcher_not_active"),
    ],
)
def test_watcher_problem_is_reported_on_the_event_workflow(
    event_workflow: Workflow,
    unit_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    installed: str | None,
    active: bool,
    problem: str,
) -> None:
    host = Host(monkeypatch)
    if installed is not None:
        text = units.render_watcher()
        if installed == "stale":
            text = text.replace("RestartSec=5", "RestartSec=30")
        (unit_dir / WATCHER_UNIT).write_text(text)
        host.enabled[WATCHER_UNIT] = "enabled"
        monkeypatch.setattr(
            systemd,
            "show",
            lambda _: {
                WATCHER_UNIT: {"ActiveState": "active" if active else "inactive"}
            },
        )

    report = unit_sync.status_report([event_workflow])

    [row] = report.workflows
    assert row.state is unit_sync.ScheduleState.NEEDS_REPAIR
    assert row.problems == (problem,)
    assert not report.orphans


def test_cli_includes_watcher_status_in_text_and_json(
    event_workflow: Workflow,
    unit_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    host = Host(monkeypatch)
    WorkflowStore().save(event_workflow)
    (unit_dir / WATCHER_UNIT).write_text(units.render_watcher())
    host.enabled[WATCHER_UNIT] = "enabled"
    monkeypatch.setattr(
        systemd,
        "show",
        lambda _: {
            WATCHER_UNIT: {
                "ActiveState": "active",
                "NRestarts": "2",
                "ExecMainStartTimestamp": f"@{STARTED.timestamp():.3f}",
            }
        },
    )

    rows, _ = unit_sync.status([event_workflow])
    assert rows[0].watcher == unit_sync.WatcherStatus(True, 2, STARTED)

    assert main(["schedules", "status", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    start_text = STARTED.astimezone().isoformat(timespec="milliseconds")
    assert payload["watcher"] == {"active": True, "restarts": 2, "started": start_text}
    assert payload["workflows"][0]["state"] == "watching"
    assert payload["workflows"][0]["next"] is None

    assert main(["schedules", "status"]) == 0
    first, last = capsys.readouterr().out.splitlines()
    assert first.endswith("\twatching\t-")
    assert last == f"event watcher\tactive\trestarts 2\tstarted {start_text}"
