"""Schedule reconciliation at the host and filesystem boundaries (004 S12)."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Trust, Workflow, WorkflowType
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import systemd, unit_sync
from bazzite_scheduler.triggers.schedule import ScheduleKind
from bazzite_scheduler.triggers.units import unit_names

FIXTURE = Path("tests/fixtures/workflows/v1/scheduled_daily.json")


class Host:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls: list[tuple[object, ...]] = []
        self.enabled: dict[str, str] = {}
        for name in ("enable", "disable", "is_enabled", "list_timers", "show"):
            monkeypatch.setattr(systemd, name, getattr(self, name))
        for name in ("daemon_reload", "reset_timer_state", "reset_failed"):
            monkeypatch.setattr(systemd, name, self._record(name))

    def _record(self, name: str) -> Callable[..., None]:
        def record(*args: object) -> None:
            self.calls.append((name, *args))

        return record

    def enable(self, unit: str, now: bool) -> None:
        self.calls.append(("enable", unit, now))
        self.enabled[unit] = "enabled"

    def disable(self, unit: str, now: bool) -> None:
        self.calls.append(("disable", unit, now))
        self.enabled[unit] = "disabled"

    def is_enabled(self, units: list[str]) -> dict[str, str]:
        self.calls.append(("is_enabled",))
        return {unit: self.enabled.get(unit, "disabled") for unit in units}

    def list_timers(self) -> dict[str, systemd.TimerInfo]:
        self.calls.append(("list_timers",))
        return {}

    def show(self, units: list[str]) -> dict[str, dict[str, str]]:
        self.calls.append(("show",))
        return {
            unit: {
                "ActiveState": "active"
                if self.enabled.get(unit) == "enabled"
                else "inactive"
            }
            for unit in units
        }

    def writes(self) -> list[tuple[object, ...]]:
        return [
            call
            for call in self.calls
            if call[0] not in {"is_enabled", "list_timers", "show"}
        ]


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> Host:
    return Host(monkeypatch)


@pytest.fixture
def daily() -> Workflow:
    return WorkflowStore().load_path(FIXTURE)


def test_sync_writes_once_and_keeps_a_rename_from_restarting_timer(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    service, timer = unit_names(daily.id, ScheduleKind.DAILY)
    assert not unit_sync.sync([daily]).problems
    assert sorted(p.name for p in unit_dir.iterdir()) == sorted((service, timer))
    assert host.writes() == [("daemon_reload",), ("enable", timer, True)]
    host.calls.clear()
    assert not unit_sync.sync([daily]).changes
    assert not host.writes()

    renamed = replace(daily, name="New name")
    assert not unit_sync.sync([renamed], daily.id).problems
    assert "Description=Bazzite Scheduler: New name" in (unit_dir / service).read_text()
    assert "Description=Bazzite Scheduler: New name" in (unit_dir / timer).read_text()
    assert host.writes() == [("daemon_reload",)]


def test_pause_resume_and_time_change_reset_only_when_needed(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    _, timer = unit_names(daily.id, ScheduleKind.DAILY)
    unit_sync.sync([daily])
    paused = replace(daily, trigger=replace(daily.trigger, enabled=False))
    host.calls.clear()
    assert not unit_sync.sync([paused]).problems
    assert (unit_dir / timer).exists()
    assert host.writes() == [("disable", timer, True)]

    host.calls.clear()
    assert not unit_sync.sync([daily]).problems
    assert host.writes() == [("reset_timer_state", timer), ("enable", timer, True)]

    host.calls.clear()
    schedule = {**(daily.trigger.schedule or {}), "time": "09:00"}
    edited = replace(daily, trigger=replace(daily.trigger, schedule=schedule))
    assert not unit_sync.sync([edited]).problems
    assert "OnCalendar=*-*-* 09:00:00" in (unit_dir / timer).read_text()
    assert host.writes() == [
        ("daemon_reload",),
        ("reset_timer_state", timer),
        ("enable", timer, True),
    ]


def test_unowned_file_survives_repair_and_remove(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    service, timer = unit_names(daily.id, ScheduleKind.DAILY)
    (unit_dir / service).write_text("belongs to another app")
    for workflows in ([daily], []):
        assert unit_sync.sync(workflows).problems
    assert (unit_dir / service).read_text() == "belongs to another app"
    assert not (unit_dir / timer).exists()
    assert not host.writes()


def test_targeted_type_change_removes_only_its_units(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    other = replace(daily, id="f432edfb-f3f6-4d79-ad02-785899d36962")
    unit_sync.sync([daily, other])
    changed = replace(daily, type=WorkflowType.MANUAL)
    assert not unit_sync.sync([changed, other], daily.id).problems
    assert sorted(p.name for p in unit_dir.iterdir()) == sorted(
        unit_names(other.id, ScheduleKind.DAILY)
    )


def test_status_batches_host_calls(daily: Workflow, unit_dir: Path, host: Host) -> None:
    workflows = [
        replace(daily, id=f"f432edfb-f3f6-4d79-ad02-{index:012d}")
        for index in range(50)
    ]
    unit_sync.sync(workflows)
    host.calls.clear()
    rows, orphans = unit_sync.status(workflows)
    assert not orphans
    assert len(rows) == 50
    assert all(row.state == "active" and not row.problems for row in rows)
    assert sorted(host.calls) == [("is_enabled",), ("list_timers",), ("show",)]


def test_untrusted_workflow_gets_no_units(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    workflow = replace(daily, trust=Trust.UNTRUSTED)
    assert not unit_sync.sync([workflow]).problems
    assert not list(unit_dir.iterdir())
    assert not host.calls


def test_remove_all_keeps_workflows_paused_and_does_not_recreate_units(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    store = WorkflowStore()
    store.save(daily)
    unit_sync.sync([daily])
    manual = replace(
        daily, id="f432edfb-f3f6-4d79-ad02-785899d36962", type=WorkflowType.MANUAL
    )
    store.save(manual)
    assert not unit_sync.remove_all(store).problems
    assert not list(unit_dir.iterdir())
    remaining = store.load(daily.id)
    assert remaining.trigger.enabled is False
    assert store.load(manual.id).type is WorkflowType.MANUAL
    assert not unit_sync.sync([remaining]).changes
    rows, orphans = unit_sync.status([remaining])
    assert not orphans and not rows[0].problems
    assert rows[0].state == "paused"
