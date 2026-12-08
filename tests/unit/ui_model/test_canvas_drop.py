from bazzite_scheduler.ui.model.canvas import (
    CanvasModel,
    build_cards,
    first_problem_index,
    insert_index,
    move_index,
)
from bazzite_scheduler.ui.model.document import WorkflowDocument
from bazzite_scheduler.ui.model.run_session import RunSession
from tests.unit.builders import make_action, make_workflow
from tests.unit.ui_model.canvas_support import REGISTRY, workflow_of

# Three rows of height 100 at y = 0, 110, 220.
ROWS = [(0.0, 100.0), (110.0, 100.0), (220.0, 100.0)]


def test_insert_index_top_between_and_bottom() -> None:
    assert insert_index(-20, ROWS) == 0
    assert insert_index(10, ROWS) == 0
    assert insert_index(60, ROWS) == 1  # lower half of the first row
    assert insert_index(105, ROWS) == 1  # in the gap
    assert insert_index(170, ROWS) == 2
    assert insert_index(500, ROWS) == 3


def test_insert_index_on_an_empty_canvas() -> None:
    assert insert_index(0, []) == 0
    assert insert_index(300, []) == 0


def make_model(*names: str) -> CanvasModel:
    document = WorkflowDocument(workflow_of(*names), REGISTRY)
    return CanvasModel(document, REGISTRY, RunSession())


def test_insertion_goes_after_the_selected_card_or_to_the_end() -> None:
    model = make_model("text-out", "text-in", "text-in")
    assert model.insertion_index() == 3
    model.select(model.document.workflow.actions[0].id)
    assert model.insertion_index() == 1
    model.select(model.document.workflow.actions[2].id)
    assert model.insertion_index() == 3
    model.select("gone")
    assert model.insertion_index() == 3


def test_first_problem_index_is_the_first_blocking_card() -> None:
    workflow = make_workflow(
        [
            make_action("test.text-out"),
            make_action("test.needs-setting"),
            make_action("test.needs-setting"),
        ]
    )
    cards = build_cards(workflow, REGISTRY, RunSession())
    assert first_problem_index(cards) == 1
    assert first_problem_index(cards[:1]) is None
    assert first_problem_index([]) is None


def test_a_kind_mismatch_blocks_a_run() -> None:
    cards = build_cards(workflow_of("url-out", "file-in"), REGISTRY, RunSession())
    assert first_problem_index(cards) == 1


def test_a_missing_input_warns_but_does_not_block() -> None:
    cards = build_cards(workflow_of("none-out", "text-in"), REGISTRY, RunSession())
    assert cards[1].warnings and not cards[1].blocking
    assert first_problem_index(cards) is None


def test_the_model_notifies_on_document_and_session_changes() -> None:
    model = make_model("text-out")
    document = model.document
    assert isinstance(document, WorkflowDocument)
    calls: list[int] = []
    model.subscribe(lambda: calls.append(1))
    model.select(None)
    model.toggle_collapsed("x")
    document.mark_save_failed("no")
    model.session.begin()
    assert len(calls) == 4
    assert model.collapsed == {"x"}


def test_move_index_accounts_for_the_card_leaving_its_place() -> None:
    # Dropping at insertion point 3 (the end) of three cards: the first card ends at index 2.
    assert move_index(0, 3) == 2
    assert move_index(0, 1) == 0  # just below itself: no change
    assert move_index(1, 1) == 1  # just above itself: no change
    assert move_index(2, 0) == 0
    assert move_index(2, 3) == 2
