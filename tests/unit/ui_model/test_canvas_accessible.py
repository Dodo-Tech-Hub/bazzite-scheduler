from datetime import UTC

from bazzite_scheduler.engine.model import RunResult
from bazzite_scheduler.ui.model.canvas import build_cards
from bazzite_scheduler.ui.model.run_session import RunSession
from tests.unit.builders import make_action, make_workflow
from tests.unit.ui_model.canvas_support import (
    REGISTRY,
    action_finished,
    action_started,
    cards_for,
    finish,
    started,
    workflow_of,
)


def test_label_has_position_and_title() -> None:
    cards = cards_for("text-out", "text-in")
    assert cards[1].accessible_label == "Step 2 of 2: Text-In"
    renamed = build_cards(
        make_workflow([make_action("test.text-out", title="Mine")]),
        REGISTRY,
        RunSession(),
    )[0]
    assert renamed.accessible_label == "Step 1 of 1: Mine"


def test_description_has_name_status_input_notch_and_warnings() -> None:
    card = cards_for("none-out", "text-in")[1]
    assert card.accessible_description == (
        "Text-In. Warning. Input: Text. Expects Text, gets nothing. Expects Text, gets nothing"
    )


def test_description_of_a_card_without_input_or_notch() -> None:
    card = cards_for("text-out")[0]
    assert card.accessible_description == "Text-Out. Ready. Input: none"


def test_description_names_the_action_when_renamed() -> None:
    card = build_cards(
        make_workflow([make_action("test.text-out", title="Mine")]),
        REGISTRY,
        RunSession(),
    )[0]
    assert card.accessible_description.startswith("Text-Out. Ready")


def test_description_says_disabled_failed_and_done() -> None:
    assert "Disabled" in cards_for("text-out", disabled=True)[0].accessible_description
    workflow = workflow_of("text-out", "text-in")
    session = RunSession()
    started(session, 2)
    action_started(session, 0)
    action_finished(session, 0, 400)
    action_started(session, 1)
    from datetime import datetime

    from bazzite_scheduler.engine import events

    session.apply(events.ActionFailed("r", datetime.now(UTC), 1, 1, "Bad"))
    finish(session, RunResult.FAILED)
    cards = build_cards(workflow, REGISTRY, session)
    assert "Done in 0.4 s" in cards[0].accessible_description
    assert "Failed" in cards[1].accessible_description


def test_description_includes_the_mismatch_warning() -> None:
    workflow = make_workflow([make_action("test.url-out"), make_action("test.file-in")])
    cards = build_cards(workflow, REGISTRY, RunSession())
    parts = cards[1].accessible_description.split(". ")
    assert parts[0] == "File-In"
    assert any("cannot use" in part for part in parts)
