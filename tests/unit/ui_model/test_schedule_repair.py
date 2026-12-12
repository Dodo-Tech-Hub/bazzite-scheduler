from datetime import UTC, datetime

import pytest

from bazzite_scheduler.triggers.unit_sync import (
    ScheduleState,
    WatcherStatus,
    WorkflowStatus,
)
from bazzite_scheduler.ui.model.schedule_repair import (
    event_diagnostics_text,
    needs_schedule_repair,
    repair_result_text,
)


def test_banner_uses_unresolved_problems_and_orphans() -> None:
    active = WorkflowStatus("id", ScheduleState.ACTIVE, None, None, ())
    broken = WorkflowStatus(
        "id", ScheduleState.NEEDS_REPAIR, None, None, ("timer_missing",)
    )
    assert not needs_schedule_repair([active], [])
    assert needs_schedule_repair([broken], [])
    assert needs_schedule_repair([], ["orphan.timer"])


@pytest.mark.parametrize(
    ("changed", "needs_repair", "message"),
    [
        (True, False, "Schedules repaired."),
        (False, False, "Schedules are in order."),
        (True, True, "Some schedules still need repair."),
    ],
)
def test_repair_result_text(changed: bool, needs_repair: bool, message: str) -> None:
    assert repair_result_text(changed, needs_repair) == message


@pytest.mark.parametrize("started", [None, datetime(2026, 12, 10, 6, 0, tzinfo=UTC)])
def test_event_diagnostics_show_restart_count_and_time(
    started: datetime | None,
) -> None:
    row = WorkflowStatus(
        "id",
        ScheduleState.NEEDS_REPAIR,
        None,
        None,
        ("watcher_not_active",),
        cooldown_hits=3,
        watcher=WatcherStatus(False, 2, started),
    )
    timestamp = (
        started.astimezone().isoformat(sep=" ", timespec="seconds")
        if started is not None
        else "Unavailable"
    )
    assert event_diagnostics_text(row).splitlines() == [
        "Managed by systemd · Restarts: 2",
        f"Last restart: {timestamp}",
        "Skipped by cooldown: 3",
        "watcher_not_active",
    ]
