from datetime import datetime, timedelta, timezone

import pytest

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import (
    ActionOutcome,
    ItemList,
    Kind,
    LogLevel,
    Reason,
    RunResult,
    Trigger,
)
from bazzite_scheduler.ui.model.run_session import (
    ButtonStates,
    RunOrigin,
    RunSession,
    UiRunState,
    format_duration,
)

T0 = datetime(2026, 12, 4, 10, 30, 0, tzinfo=timezone(timedelta(hours=1)))


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def started(total: int = 2) -> events.RunStarted:
    return events.RunStarted("r1", T0, "w", "Flow", Trigger.EDITOR, total)


def finished(
    result: RunResult,
    reason: Reason | None = None,
    message: str | None = None,
    seconds: float = 1.0,
) -> events.RunFinished:
    return events.RunFinished(
        "r1", at(seconds), result, reason, message, at(seconds), None
    )


def state_of(session: RunSession) -> UiRunState:
    return session.state


def begin_run(session: RunSession) -> None:
    session.begin()
    assert state_of(session) is UiRunState.STARTING
    session.apply(started())


def test_format_duration() -> None:
    assert format_duration(400) == "0.4 s"
    assert format_duration(12_000) == "12 s"
    assert format_duration(185_000) == "3 min 5 s"
    assert format_duration(60_000) == "1 min 0 s"


def test_a_successful_run_walks_the_states() -> None:
    session = RunSession()
    assert session.status_line().text == "Ready"
    begin_run(session)
    assert state_of(session) is UiRunState.RUNNING
    assert session.total == 2 and session.run_id == "r1"
    session.apply(events.ActionStarted("r1", at(0), 0, "a", "Emit", 0))
    assert session.current == 0
    line = session.status_line()
    assert line.text == "Running: Emit (1 of 2)"
    assert line.spinner
    out = ItemList.of(Kind.TEXT, ["x", "y"])
    session.apply(events.ActionFinished("r1", at(0.4), 0, 400, out))
    assert session.per_action[0].outcome is ActionOutcome.SUCCEEDED
    assert session.per_action[0].duration_ms == 400
    session.apply(finished(RunResult.SUCCEEDED, seconds=12))
    assert state_of(session) is UiRunState.IDLE
    assert session.result is RunResult.SUCCEEDED
    assert session.elapsed_ms == 12_000
    assert session.status_line().text == "Workflow completed in 12 s"
    assert not session.status_line().spinner


def test_outputs_keep_the_first_200_values_and_a_count() -> None:
    session = RunSession()
    begin_run(session)
    values = [str(n) for n in range(250)]
    session.apply(
        events.ActionFinished("r1", at(1), 0, 5, ItemList.of(Kind.FILE, values))
    )
    results = session.per_action[0].results
    assert results is not None
    assert (results.kind, results.count, results.more) == (Kind.FILE, 250, 50)
    assert results.first_values == tuple(values[:200])


def test_failed_action_status_and_error() -> None:
    session = RunSession()
    begin_run(session)
    session.apply(events.ActionStarted("r1", at(0), 1, "id", "Copy Files", 0))
    session.apply(events.ActionFailed("r1", at(1), 1, 30, "No such folder."))
    session.apply(finished(RunResult.FAILED, Reason.ACTION_FAILED, "No such folder."))
    state = session.per_action[1]
    assert state.outcome is ActionOutcome.FAILED
    assert state.error == "No such folder."
    assert session.status_line().text == "Workflow failed: Copy Files"


def test_timed_out_stopped_and_already_running_texts() -> None:
    session = RunSession()
    begin_run(session)
    session.apply(finished(RunResult.FAILED, Reason.TIMED_OUT, "Too slow"))
    assert session.status_line().text == "Workflow failed: Timed out"
    begin_run(session)
    session.request_stop()
    assert state_of(session) is UiRunState.STOPPING
    session.apply(finished(RunResult.STOPPED))
    assert session.status_line().text == "Workflow stopped"
    session.begin()
    session.apply(finished(RunResult.SKIPPED, Reason.ALREADY_RUNNING, "busy"))
    assert state_of(session) is UiRunState.IDLE
    assert session.status_line().text == "This workflow is already running"


def test_a_refused_start_returns_to_idle() -> None:
    session = RunSession()
    session.begin()
    session.apply(finished(RunResult.SKIPPED, Reason.NEEDS_REVIEW, "Review it first."))
    assert state_of(session) is UiRunState.IDLE
    assert session.elapsed_ms == 0
    assert session.status_line().text == "Review it first."


def test_pause_resume_and_next_index() -> None:
    session = RunSession()
    begin_run(session)
    session.apply(events.Paused("r1", at(0), 1))
    assert state_of(session) is UiRunState.PAUSED and session.next_index == 1
    assert session.status_line().text == "Workflow paused"
    session.apply(events.Resumed("r1", at(1), 1))
    assert state_of(session) is UiRunState.RUNNING and session.next_index is None


def test_show_when_run_waits_for_an_answer() -> None:
    session = RunSession()
    begin_run(session)
    question = events.ShowWhenRun("r1", at(0), 0, {}, ())
    session.apply(question)
    assert state_of(session) is UiRunState.WAITING_FOR_ANSWER
    assert session.pending_question is question
    session.answered()
    assert state_of(session) is UiRunState.RUNNING and session.pending_question is None


def test_skipped_actions_are_recorded() -> None:
    session = RunSession()
    begin_run(session)
    session.apply(events.ActionSkipped("r1", at(0), 0, "Emit"))
    assert session.per_action[0].outcome is ActionOutcome.SKIPPED


def test_log_rows_and_text_with_indentation() -> None:
    session = RunSession()
    begin_run(session)
    session.apply(events.LogEntry("r1", at(1), None, 0, LogLevel.INFO, "Started"))
    session.apply(events.LogEntry("r1", at(2), None, 1, LogLevel.WARNING, "Careful"))
    session.apply(events.LogEntry("r1", at(3), None, 2, LogLevel.ERROR, "Broke"))
    depths = [row.depth for row in session.log]
    assert depths == [0, 1, 2]
    assert session.log[1].icon_name == "dialog-warning-symbolic"
    assert session.log_text().splitlines() == [
        "10:30:01  Started",
        "  10:30:02  Warning: Careful",
        "    10:30:03  Error: Broke",
    ]


def test_a_new_run_resets_the_old_one() -> None:
    session = RunSession()
    begin_run(session)
    session.apply(events.LogEntry("r1", at(1), 0, 0, LogLevel.INFO, "Old"))
    session.apply(events.ActionFinished("r1", at(1), 0, 5, ItemList.empty()))
    session.apply(finished(RunResult.SUCCEEDED))
    begin_run(session)
    assert session.log == [] and session.per_action == {} and session.result is None


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (UiRunState.IDLE, ButtonStates(True, True, False, True)),
        (UiRunState.STARTING, ButtonStates(False, False, False, False)),
        (UiRunState.RUNNING, ButtonStates(False, True, True, False)),
        (UiRunState.PAUSED, ButtonStates(True, True, True, False)),
        (UiRunState.WAITING_FOR_ANSWER, ButtonStates(False, False, True, False)),
        (UiRunState.STOPPING, ButtonStates(False, False, False, False)),
    ],
)
def test_button_states(state: UiRunState, expected: ButtonStates) -> None:
    session = RunSession()
    session.state = state
    assert session.buttons() == expected


def test_a_run_elsewhere_keeps_run_and_enables_stop() -> None:
    session = RunSession()
    session.set_elsewhere(Trigger.SCHEDULE)
    assert session.status_line().text == "Running from Schedule"
    assert session.buttons() == ButtonStates(True, True, True, True)
    assert session.origin is RunOrigin.ELSEWHERE
    session.set_elsewhere(None)
    assert state_of(session) is UiRunState.IDLE
    assert session.status_line().text == "Ready"
    assert session.buttons(active_elsewhere=True).stop


def test_subscribers_hear_changes() -> None:
    session = RunSession()
    calls: list[int] = []
    session.subscribe(lambda: calls.append(1))
    session.begin()
    session.apply(started())
    assert len(calls) == 2


def test_a_refused_start_after_a_run_shows_the_refusal_not_the_old_run() -> None:
    session = RunSession()
    begin_run(session)
    session.apply(events.LogEntry("r1", at(1), 0, 0, LogLevel.INFO, "Old"))
    session.apply(events.ActionFinished("r1", at(1), 0, 5, ItemList.empty()))
    session.apply(finished(RunResult.SUCCEEDED))
    assert session.cards_shown
    session.begin()
    session.apply(
        events.RunFinished(
            "r2",
            at(5),
            RunResult.SKIPPED,
            Reason.NEEDS_REVIEW,
            "Review it.",
            at(5),
            None,
        )
    )
    assert session.log == [] and session.per_action == {}
    assert not session.cards_shown
    assert session.run_id == "r2"
    assert session.status_line().text == "Review it."


@pytest.mark.parametrize("late", ["paused", "resumed"])
def test_late_pause_and_resume_events_do_not_undo_stopping(late: str) -> None:
    session = RunSession()
    begin_run(session)
    session.request_stop()
    event = (
        events.Paused("r1", at(1), 1)
        if late == "paused"
        else events.Resumed("r1", at(1), 1)
    )
    session.apply(event)
    assert state_of(session) is UiRunState.STOPPING
