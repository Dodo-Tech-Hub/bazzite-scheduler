"""Step and Show when run as the session sees them (FR-052, FR-053, US7)."""

from datetime import UTC, datetime, timedelta

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import RunResult, Trigger
from bazzite_scheduler.ui.model.run_session import (
    ButtonStates,
    RunSession,
    UiRunState,
)

T0 = datetime(2026, 12, 4, 10, 30, 0, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def state_of(session: RunSession) -> UiRunState:
    return session.state


def running(total: int = 3) -> RunSession:
    session = RunSession()
    session.begin()
    session.apply(events.RunStarted("r1", T0, "w", "Flow", Trigger.EDITOR, total))
    return session


def test_paused_gives_the_next_index_and_the_status_text() -> None:
    session = running()
    session.apply(events.Paused("r1", at(1), 1))
    assert state_of(session) is UiRunState.PAUSED
    assert session.next_index == 1
    assert session.status_line().text == "Workflow paused"
    session.apply(events.Resumed("r1", at(2), 1))
    assert state_of(session) is UiRunState.RUNNING
    assert session.next_index is None


def test_paused_buttons_run_resumes_step_runs_one_and_stop_is_on() -> None:
    session = running()
    session.apply(events.Paused("r1", at(1), 1))
    assert session.buttons() == ButtonStates(
        run=True, step=True, stop=True, editable=False
    )


def test_waiting_for_an_answer_only_allows_stop() -> None:
    session = running()
    session.apply(events.ShowWhenRun("r1", at(1), 0, {}, ()))
    assert session.buttons() == ButtonStates(
        run=False, step=False, stop=True, editable=False
    )


def test_running_allows_step_and_stop() -> None:
    assert running().buttons() == ButtonStates(
        run=False, step=True, stop=True, editable=False
    )


def test_a_question_sets_pending_question_and_an_answer_goes_back_to_running() -> None:
    session = running()
    question = events.ShowWhenRun("r1", at(1), 0, {"text": "hi"}, ())
    session.apply(question)
    assert state_of(session) is UiRunState.WAITING_FOR_ANSWER
    assert session.pending_question is question
    session.answered()
    assert state_of(session) is UiRunState.RUNNING
    assert session.pending_question is None


def test_run_finished_clears_the_pending_question() -> None:
    session = running()
    session.apply(events.ShowWhenRun("r1", at(1), 0, {}, ()))
    session.apply(
        events.RunFinished("r1", at(2), RunResult.STOPPED, None, None, at(2), None)
    )
    assert session.pending_question is None
    assert state_of(session) is UiRunState.IDLE


def test_a_stopping_run_takes_no_new_question() -> None:
    session = running()
    session.request_stop()
    session.apply(events.ShowWhenRun("r1", at(1), 0, {}, ()))
    assert state_of(session) is UiRunState.STOPPING
    assert session.pending_question is None
