from datetime import UTC, datetime

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import ItemList, RunResult, Trigger
from bazzite_scheduler.ui.model.document import SetSwitch, WorkflowDocument
from bazzite_scheduler.ui.model.run_session import RunSession
from tests.unit.builders import emit_text, make_workflow

NOW = datetime(2026, 12, 4, tzinfo=UTC)


def finished_session() -> RunSession:
    session = RunSession()
    session.begin()
    session.apply(events.RunStarted("r", NOW, "w", "n", Trigger.EDITOR, 1))
    session.apply(events.ActionFinished("r", NOW, 0, 3, ItemList.empty()))
    session.apply(
        events.RunFinished("r", NOW, RunResult.SUCCEEDED, None, None, NOW, None)
    )
    return session


def test_an_edit_clears_the_card_states_of_the_last_run() -> None:
    action = emit_text("a")
    document = WorkflowDocument(make_workflow([action]), load_registry())
    session = finished_session()
    session.watch(document)
    assert session.per_action
    document.apply(SetSwitch(action.id, "disabled", True))
    assert session.per_action == {}
    assert not session.has_card_states or session.result is not None


def test_saving_does_not_clear_them() -> None:
    document = WorkflowDocument(make_workflow([emit_text("a")]), load_registry())
    session = finished_session()
    session.watch(document)
    document.mark_saved("2026-12-05T10:00:00.000+01:00")
    assert session.per_action


def test_unsubscribing_stops_clearing() -> None:
    action = emit_text("a")
    document = WorkflowDocument(make_workflow([action]), load_registry())
    session = finished_session()
    session.watch(document)()
    document.apply(SetSwitch(action.id, "disabled", True))
    assert session.per_action
