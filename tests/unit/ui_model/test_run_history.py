from dataclasses import replace
from datetime import timedelta

from bazzite_scheduler.engine.model import Reason, RunResult, Trigger
from bazzite_scheduler.ui.model.run_history import history_rows
from tests.unit.ui_model.test_run_session_log import T0, record


def test_history_rows_show_run_metadata_and_log_target() -> None:
    first = replace(record(), ended=T0 + timedelta(seconds=1.5))
    newest = replace(
        first,
        run_id="newest",
        trigger=Trigger.SCHEDULE,
        started=T0 + timedelta(seconds=2),
        ended=T0 + timedelta(seconds=2),
        result=RunResult.SKIPPED,
        reason=Reason.ALREADY_RUNNING,
    )
    rows = history_rows([first, newest])
    assert [
        (row.run_id, row.start, row.trigger, row.duration, row.result) for row in rows
    ] == [
        (
            "newest",
            "2026-12-04 10:30:02",
            "Schedule",
            "0.0 s",
            "Skipped: Already running",
        ),
        (first.run_id, "2026-12-04 10:30:00", "Editor", "1.5 s", "Succeeded"),
    ]


def test_history_keeps_only_the_newest_100() -> None:
    records = [
        replace(record(), run_id=str(index), started=T0 + timedelta(minutes=index))
        for index in range(102)
    ]
    assert [row.run_id for row in history_rows(records)] == [
        str(i) for i in range(101, 1, -1)
    ]
    assert history_rows([]) == ()


def test_unfinished_record_has_no_duration() -> None:
    (row,) = history_rows([replace(record(), ended=None, result=None)])
    assert (row.result, row.duration) == ("Running", "—")


def test_history_shows_the_event_label_and_supports_older_records() -> None:
    older = replace(record(), trigger=Trigger.EVENT)
    newer = replace(older, started=T0 + timedelta(seconds=1), event="Steam Deck woke")
    assert [row.trigger for row in history_rows([older, newer])] == [
        "Event: Steam Deck woke",
        "Event",
    ]
