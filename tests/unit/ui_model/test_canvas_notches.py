from pathlib import Path

import pytest

from bazzite_scheduler.engine.checks import IssueCode, JunctionState, check, junctions
from bazzite_scheduler.ui.model.canvas import NotchState
from tests.unit.ui_model.canvas_support import REGISTRY, cards_for, workflow_of


def notch(*names: str, index: int = -1) -> tuple[NotchState, str]:
    card = cards_for(*names)[index]
    return card.notch.state, card.notch.text


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (("file-out", "file-in"), (NotchState.MATCH, "Files")),
        (("text-out", "text-in"), (NotchState.MATCH, "Text")),
        (("url-out", "file-or-url-in"), (NotchState.MATCH, "URLs")),
        (("any-out", "text-in"), (NotchState.MATCH, "Items")),
        (("text-out", "file-in"), (NotchState.CONVERTED, "Text to Files")),
        (("text-out", "file-or-url-in"), (NotchState.CONVERTED, "Text to Files")),
        (("url-out", "file-in"), (NotchState.MISMATCH, "Expects Files, gets URLs")),
        (("file-out", "file-or-url-in"), (NotchState.MATCH, "Files")),
        (
            ("none-out", "file-or-url-in"),
            (NotchState.NO_INPUT, "Expects Files or URLs, gets nothing"),
        ),
    ],
)
def test_notch_state_and_text(
    names: tuple[str, ...], expected: tuple[NotchState, str]
) -> None:
    assert notch(*names) == expected


def test_text_to_urls_is_converted() -> None:
    from bazzite_scheduler.engine.model import Kind
    from bazzite_scheduler.ui.model.canvas import build_cards
    from bazzite_scheduler.ui.model.run_session import RunSession
    from tests.unit.builders import make_action, make_workflow
    from tests.unit.fake_actions import make_registry
    from tests.unit.ui_model.canvas_support import definition

    registry = make_registry(
        definition("t", set(), Kind.TEXT, input_optional=True),
        definition("u", {Kind.URL}, Kind.URL),
    )
    cards = build_cards(
        make_workflow([make_action("test.t"), make_action("test.u")]),
        registry,
        RunSession(),
    )
    assert (cards[1].notch.state, cards[1].notch.text) == (
        NotchState.CONVERTED,
        "Text to URLs",
    )


def test_ignored_input() -> None:
    cards = cards_for("url-out", "file-in", ignore_input=True)
    assert cards[1].notch.state is NotchState.IGNORED
    assert cards[1].notch.text == "Input ignored"
    assert not cards[1].warnings


def test_no_top_notch_for_an_action_without_input() -> None:
    cards = cards_for("text-out", "text-out")
    assert [c.notch.state for c in cards] == [NotchState.NONE, NotchState.NONE]
    assert cards[0].notch.text == ""


def test_disabled_cards_are_skipped_for_the_notch_below() -> None:
    workflow = workflow_of("url-out", "text-in", "file-in")
    from dataclasses import replace

    disabled = replace(
        workflow,
        actions=(
            workflow.actions[0],
            replace(workflow.actions[1], disabled=True),
            workflow.actions[2],
        ),
    )
    from bazzite_scheduler.ui.model.canvas import build_cards
    from bazzite_scheduler.ui.model.run_session import RunSession

    built = build_cards(disabled, REGISTRY, RunSession())
    assert built[1].notch.state is NotchState.NONE
    assert built[2].notch.state is NotchState.MISMATCH
    assert built[2].notch.text == "Expects Files, gets URLs"


def test_mismatch_and_no_input_are_warnings() -> None:
    mismatch = cards_for("url-out", "file-in")[1]
    assert mismatch.status.value == "warning"
    assert any("cannot use" in w for w in mismatch.warnings)
    missing = cards_for("none-out", "text-in")[1]
    assert missing.warnings == ("Expects Text, gets nothing",)


def test_the_notch_text_is_part_of_the_accessible_description() -> None:
    card = cards_for("url-out", "file-in")[1]
    assert "Expects Files, gets URLs" in card.accessible_description
    card = cards_for("text-out", "file-in")[1]
    assert "Text to Files" in card.accessible_description


def test_every_mismatch_has_a_kind_mismatch_issue_and_the_reverse() -> None:
    names = (
        "text-out",
        "url-out",
        "file-in",
        "text-in",
        "file-or-url-in",
        "none-out",
        "file-in",
    )
    workflow = workflow_of(*names)
    mismatched = {
        j.action_index
        for j in junctions(workflow, REGISTRY)
        if j.state is JunctionState.MISMATCH
    }
    flagged = {
        i.action_index
        for i in check(workflow, REGISTRY)
        if i.code is IssueCode.KIND_MISMATCH
    }
    assert mismatched == flagged
    cards = cards_for(*names)
    assert {
        i for i, c in enumerate(cards) if c.notch.state is NotchState.MISMATCH
    } == mismatched


def test_the_shipped_fixtures_build_cards_with_the_real_registry(
    tmp_path: Path,
) -> None:
    from bazzite_scheduler.actions import load_registry
    from bazzite_scheduler.storage.workflows import WorkflowStore
    from bazzite_scheduler.ui.model.canvas import build_cards, first_problem_index
    from bazzite_scheduler.ui.model.run_session import RunSession

    folder = Path(__file__).resolve().parents[2] / "fixtures" / "workflows" / "ui"
    registry = load_registry()
    store = WorkflowStore(tmp_path / "store")
    for path in sorted(folder.glob("*.json")):
        workflow = store.import_bytes(path.read_bytes())
        cards = build_cards(workflow, registry, RunSession())
        assert len(cards) == len(workflow.actions)
        blocked = first_problem_index(cards) is not None
        assert blocked == any(
            i.blocks_run
            for i in check(workflow, registry)
            if i.action_index is not None
        )
    mismatch = store.import_bytes((folder / "mismatch.json").read_bytes())
    states = [c.notch.state for c in build_cards(mismatch, registry, RunSession())]
    assert NotchState.MISMATCH in states
