"""Schedule reconciliation and diagnostics against isolated files and a fake manager."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage.schedule_state import ScheduleState, ScheduleStateStore
from bazzite_scheduler.triggers import systemd, unit_sync
from bazzite_scheduler.triggers.schedule import ScheduleKind
from bazzite_scheduler.triggers.units import unit_names
from tests.unit.triggers.test_unit_sync import Host
from tests.unit.triggers.test_unit_sync import daily as daily_fixture
from tests.unit.triggers.test_unit_sync import host as host_fixture

daily = daily_fixture
host = host_fixture


def test_advanced_keeps_normalization_and_repairs_raw_metadata(
    daily: Workflow, unit_dir: Path, host: Host, monkeypatch: pytest.MonkeyPatch
) -> None:
    normalized = "Mon..Fri *-*-* 08:00:00"
    analyzed: list[str] = []

    def analyze(
        expression: str, _: int, base: datetime | None = None
    ) -> systemd.CalendarResult:
        analyzed.append(expression)
        return systemd.CalendarResult(
            True, None, normalized, (datetime(2027, 1, 1, 8, tzinfo=UTC),)
        )

    monkeypatch.setattr(systemd, "analyze_calendar", analyze)
    original = {
        "kind": "advanced",
        "expression": "Mon..Fri 08:00",
        "catch_up": True,
        "random_delay_minutes": 0,
        "if_running": "skip",
    }
    workflow = replace(daily, trigger=replace(daily.trigger, schedule=original))
    _, timer = unit_names(workflow.id, ScheduleKind.ADVANCED)
    assert not unit_sync.sync([workflow]).problems
    text = (unit_dir / timer).read_text()
    assert f"OnCalendar={normalized}\n" in text
    assert "# Calendar expression: Mon..Fri 08:00\n" in text
    assert f"# Normalized calendar: {normalized}\n" in text

    changed = replace(
        workflow,
        trigger=replace(
            workflow.trigger, schedule={**original, "expression": normalized}
        ),
    )
    rows, _ = unit_sync.status([changed])
    assert rows[0].problems == ("unit_out_of_date",)
    assert analyzed == ["Mon..Fri 08:00"]
    host.calls.clear()
    assert not unit_sync.sync([changed]).problems
    assert analyzed == ["Mon..Fri 08:00", normalized]
    assert host.writes() == [("daemon_reload",)]
    assert f"# Calendar expression: {normalized}\n" in (unit_dir / timer).read_text()
    rows, _ = unit_sync.status([changed])
    assert rows[0].problems == ()


def test_at_login_enables_and_disables_service_without_starting_it(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    workflow = replace(
        daily,
        trigger=replace(
            daily.trigger,
            schedule={
                "kind": "at_login",
                "catch_up": True,
                "random_delay_minutes": 0,
                "if_running": "skip",
            },
        ),
    )
    (service,) = unit_names(workflow.id, ScheduleKind.AT_LOGIN)
    assert not unit_sync.sync([workflow]).problems
    assert [path.name for path in unit_dir.iterdir()] == [service]
    assert host.writes() == [("daemon_reload",), ("enable", service, False)]
    paused = replace(workflow, trigger=replace(workflow.trigger, enabled=False))
    host.calls.clear()
    assert not unit_sync.sync([paused]).problems
    assert host.writes() == [("disable", service, False)]
    assert (unit_dir / service).exists()
    rows, _ = unit_sync.status([paused])
    assert (rows[0].state, rows[0].problems) == (unit_sync.ScheduleState.PAUSED, ())


def test_removal_unlinks_orphans_and_clears_schedule_state(
    daily: Workflow, unit_dir: Path, host: Host
) -> None:
    service, timer = unit_names(daily.id, ScheduleKind.DAILY)
    assert not unit_sync.sync([daily]).problems
    (unit_dir / timer).unlink()
    wants = unit_dir / "timers.target.wants"
    wants.mkdir()
    dangling = wants / timer
    dangling.symlink_to(Path("..") / timer)
    unrelated = wants / "another-app.timer"
    unrelated.symlink_to("../another-app.timer")
    state = ScheduleStateStore()
    state.write(daily.id, ScheduleState(last_end=datetime(2027, 1, 1, tzinfo=UTC)))

    rows, orphans = unit_sync.status([])
    assert not rows
    assert orphans == sorted((service, timer))
    host.calls.clear()
    assert not unit_sync.sync([]).problems
    assert not (unit_dir / service).exists()
    assert not dangling.is_symlink()
    assert unrelated.is_symlink()
    assert daily.id not in state.list_ids()
    assert ("daemon_reload",) in host.writes()


@pytest.mark.parametrize(
    ("change", "problems"),
    [
        ("remove_service", {"service_missing"}),
        ("remove_timer", {"timer_missing"}),
        ("rename", {"unit_out_of_date"}),
        ("disable", {"enabled_mismatch", "timer_not_active"}),
        ("inactivate", {"timer_not_active"}),
        ("replace_service", {"not_owned"}),
    ],
)
def test_status_reports_unit_drift_codes(
    daily: Workflow,
    unit_dir: Path,
    host: Host,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
    problems: set[str],
) -> None:
    service, timer = unit_names(daily.id, ScheduleKind.DAILY)
    assert not unit_sync.sync([daily]).problems
    match change:
        case "remove_service":
            (unit_dir / service).unlink()
        case "remove_timer":
            (unit_dir / timer).unlink()
        case "rename":
            daily = replace(daily, name="Changed workflow name")
        case "disable":
            host.enabled[timer] = "disabled"
        case "inactivate":
            monkeypatch.setattr(
                systemd,
                "show",
                lambda names: {name: {"ActiveState": "inactive"} for name in names},
            )
        case "replace_service":
            (unit_dir / service).write_text("Another app owns this file.")

    host.calls.clear()
    rows, orphans = unit_sync.status([daily])
    assert not orphans
    assert rows[0].state == unit_sync.ScheduleState.NEEDS_REPAIR
    assert set(rows[0].problems) == problems
    assert not host.writes()
