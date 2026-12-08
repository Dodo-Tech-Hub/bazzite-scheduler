"""Log rows with durations, the stored record replacing the live log, and a run that cannot start."""

from datetime import datetime, timedelta, timezone

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import (
    ActionLog,
    ActionOutcome,
    ItemList,
    LogEntry,
    LogLevel,
    RunRecord,
    RunResult,
    Trigger,
)
from bazzite_scheduler.ui.model.run_session import (
    RunSession,
    UiRunState,
    log_text,
    rows_from_record,
)

T0 = datetime(2026, 12, 4, 10, 30, 0, tzinfo=timezone(timedelta(hours=1)))


def record() -> RunRecord:
    return RunRecord(
        "r1",
        "w",
        "Flow",
        Trigger.EDITOR,
        T0,
        T0,
        RunResult.SUCCEEDED,
        None,
        None,
        3600,
        ItemList.empty(),
        (ActionLog(0, "a", "d", "Emit", ActionOutcome.SUCCEEDED, duration_ms=1500),),
        (
            LogEntry(T0, 0, 0, LogLevel.INFO, "Emit"),
            LogEntry(T0, 0, 1, LogLevel.WARNING, "careful"),
        ),
    )


def test_each_action_gets_a_row_with_its_log_entries_nested_and_its_duration() -> None:
    session = RunSession()
    session.begin()
    session.apply(events.RunStarted("r1", T0, "w", "Flow", Trigger.EDITOR, 2))
    session.apply(events.ActionStarted("r1", T0, 0, "a", "Emit", 0))
    session.apply(events.LogEntry("r1", T0, 0, 0, LogLevel.INFO, "inside"))
    session.apply(events.LogEntry("r1", T0, 0, 1, LogLevel.INFO, "deeper"))
    session.apply(events.ActionFinished("r1", T0, 0, 1500, ItemList.empty()))
    session.apply(events.ActionFailed("r1", T0, 1, 20, "Broke"))
    assert [(r.depth, r.duration_ms, r.message) for r in session.log] == [
        (0, 1500, "Emit"),
        (1, None, "inside"),
        (2, None, "deeper"),
        (1, None, "Broke"),
    ]
    assert session.log[-1].level is LogLevel.ERROR


def test_rows_from_a_record_carry_depth_level_and_duration() -> None:
    rows = rows_from_record(record())
    assert [(r.depth, r.duration_ms) for r in rows] == [(0, 1500), (1, None), (2, None)]
    assert (
        log_text(rows)
        == "10:30:00  Emit\n  10:30:00  Emit\n    10:30:00  Warning: careful"
    )


def test_the_stored_record_replaces_the_log_of_a_finished_run_only() -> None:
    session = RunSession()
    session.begin()
    session.apply(events.RunStarted("r1", T0, "w", "Flow", Trigger.EDITOR, 1))
    session.finish_with_record(record())
    assert session.log == []  # still running
    session.apply(
        events.RunFinished("r1", T0, RunResult.SUCCEEDED, None, None, T0, None)
    )
    session.finish_with_record(record())
    assert len(session.log) == 3


def test_abort_returns_to_idle_with_a_failed_status() -> None:
    session = RunSession()
    session.begin()
    session.abort("Disk full")
    assert session.state is UiRunState.IDLE
    assert session.status_line().text == "Workflow failed: Disk full"
