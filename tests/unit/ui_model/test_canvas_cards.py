from typing import Any

import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import ItemList, Kind, RunResult
from bazzite_scheduler.ui.model.canvas import (
    CanvasModel,
    CardStatus,
    build_cards,
)
from bazzite_scheduler.ui.model.document import SetSwitch, WorkflowDocument
from bazzite_scheduler.ui.model.library import FALLBACK_ICON, icon_for
from bazzite_scheduler.ui.model.run_session import RunSession
from tests.unit.builders import make_action, make_workflow
from tests.unit.ui_model.canvas_support import (
    NOW,
    REGISTRY,
    action_finished,
    action_started,
    cards_for,
    finish,
    started,
    workflow_of,
)


def test_title_subtitle_and_icon() -> None:
    (plain,) = cards_for("text-out")
    assert plain.title == "Text-Out".title() or plain.title == "Text-Out"
    assert plain.subtitle is None
    assert plain.icon_name == icon_for("Text")
    renamed = build_cards(
        make_workflow([make_action("test.text-out", title="My Step")]),
        REGISTRY,
        RunSession(),
    )[0]
    assert renamed.title == "My Step"
    assert renamed.subtitle == "Text-Out"


def test_unknown_action_card() -> None:
    workflow = make_workflow([make_action("nothing.here")])
    (card,) = build_cards(workflow, REGISTRY, RunSession())
    assert card.unknown
    assert card.title == "Unknown action: nothing.here"
    assert card.icon_name == "dialog-question-symbolic"
    assert not (card.accepts_input or card.provides_items or card.can_show_when_run)
    assert card.warnings
    assert card.status is CardStatus.WARNING


def test_flags_and_switches() -> None:
    (card,) = cards_for("file-in", disabled=True, ignore_input=True, show_when_run=True)
    assert card.disabled and card.ignore_input and card.show_when_run
    assert card.accepts_input and card.provides_items and card.can_show_when_run
    (out,) = cards_for("none-out")
    assert not out.accepts_input and not out.provides_items
    (restricted,) = cards_for("needs-setting")
    assert not restricted.can_show_when_run


def test_setting_problems_and_warnings_from_check() -> None:
    (card,) = cards_for("needs-setting")
    assert set(card.setting_problems) == {"name"}
    assert "needs a value" in card.setting_problems["name"]
    assert card.warnings == (card.setting_problems["name"],)
    assert card.blocking
    assert card.status is CardStatus.WARNING


def test_status_ready_warning_and_disabled() -> None:
    (ready,) = cards_for("text-out")
    assert (ready.status, ready.status_text) == (CardStatus.READY, "Ready")
    (off,) = cards_for("needs-setting", disabled=True)
    assert (off.status, off.status_text) == (CardStatus.SKIPPED, "Disabled")


def test_status_during_and_after_a_run() -> None:
    workflow = workflow_of("text-out", "text-in", "text-in", "text-in")
    session = RunSession()
    started(session, 4)
    action_started(session, 0)
    cards = build_cards(workflow, REGISTRY, session)
    assert cards[0].status is CardStatus.RUNNING
    assert cards[1].status is CardStatus.READY  # not reached yet during an active run
    action_finished(session, 0)
    action_started(session, 1)
    session.apply(events.ActionFailed("r", NOW, 1, 20, "Broke"))
    finish(session, RunResult.FAILED)
    cards = build_cards(workflow, REGISTRY, session)
    assert (cards[0].status, cards[0].status_text, cards[0].duration_ms) == (
        CardStatus.DONE,
        "Done in 1.3 s",
        1300,
    )
    assert cards[1].status is CardStatus.FAILED
    assert cards[1].error == "Broke"
    assert cards[1].duration_ms == 20
    assert (
        cards[2].status is CardStatus.SKIPPED and cards[3].status is CardStatus.SKIPPED
    )


def test_a_failed_card_wins_over_everything() -> None:
    workflow = make_workflow([make_action("test.needs-setting", disabled=True)])
    session = RunSession()
    started(session, 1)
    action_started(session, 0)
    session.apply(events.ActionFailed("r", NOW, 0, 1, "No"))
    (card,) = build_cards(workflow, REGISTRY, session)
    assert card.status is CardStatus.FAILED


def test_paused_marks_the_next_card() -> None:
    workflow = workflow_of("text-out", "text-in")
    session = RunSession()
    started(session, 2)
    action_started(session, 0)
    action_finished(session, 0)
    session.apply(events.Paused("r", NOW, 1))
    cards = build_cards(workflow, REGISTRY, session)
    assert cards[0].status is CardStatus.DONE
    assert cards[1].status is CardStatus.NEXT
    assert cards[1].status_text == "Next"


def test_skipped_action_event() -> None:
    workflow = workflow_of("text-out")
    session = RunSession()
    started(session, 1)
    session.apply(events.ActionSkipped("r", NOW, 0, "x"))
    (card,) = build_cards(workflow, REGISTRY, session)
    assert card.status is CardStatus.SKIPPED


def test_results_view_on_the_card() -> None:
    workflow = workflow_of("text-out")
    session = RunSession()
    started(session, 1)
    action_started(session, 0)
    session.apply(
        events.ActionFinished("r", NOW, 0, 5, ItemList.of(Kind.TEXT, ["a", "b"]))
    )
    (card,) = build_cards(workflow, REGISTRY, session)
    assert card.results is not None
    assert (card.results.kind, card.results.count, card.results.first_values) == (
        Kind.TEXT,
        2,
        ("a", "b"),
    )


def test_collapsed_comes_from_the_session_set() -> None:
    workflow = workflow_of("text-out")
    (card,) = build_cards(
        workflow, REGISTRY, RunSession(), collapsed={workflow.actions[0].id}
    )
    assert card.collapsed


def test_position_and_total() -> None:
    cards = cards_for("text-out", "text-in", "text-in")
    assert [(c.position, c.total) for c in cards] == [(1, 3), (2, 3), (3, 3)]


def test_an_edit_clears_the_last_run_states_on_the_cards() -> None:
    workflow = workflow_of("text-out", "text-in")
    document = WorkflowDocument(workflow, load_registry())
    session = RunSession()
    session.watch(document)
    started(session, 2)
    action_started(session, 0)
    action_finished(session, 0)
    finish(session)
    model = CanvasModel(document, REGISTRY, session)
    assert model.cards[0].status is CardStatus.DONE
    document.workflow = workflow  # keep the test registry's actions
    document.registry = REGISTRY
    document.apply(SetSwitch(workflow.actions[1].id, "disabled", True))
    assert [c.status for c in model.cards] == [CardStatus.READY, CardStatus.SKIPPED]
    assert model.cards[1].status_text == "Disabled"


def test_unknown_category_icon_falls_back() -> None:
    assert icon_for("Somewhere Else") == FALLBACK_ICON


def test_cards_are_built_once_per_change(monkeypatch: pytest.MonkeyPatch) -> None:
    from bazzite_scheduler.ui.model import canvas as canvas_module

    calls: list[int] = []
    real = canvas_module.build_cards

    def counting(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(canvas_module, "build_cards", counting)
    action = make_action("test.text-out")
    registry = REGISTRY
    document = WorkflowDocument(make_workflow([action]), registry)
    session = RunSession()
    model = CanvasModel(document, registry, session)
    first = model.cards
    assert model.cards is first and model.first_problem() is None
    assert model.warning_count == 0
    assert len(calls) == 1
    session.begin()
    assert model.cards is not first
    assert len(calls) == 2
    model.toggle_collapsed(action.id)
    _ = model.cards
    assert len(calls) == 3
    document.apply(SetSwitch(action.id, "disabled", True))
    assert model.cards[0].disabled
    assert len(calls) == 4
