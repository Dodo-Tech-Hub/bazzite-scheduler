"""US3.1 to US3.5: notches, disabled cards, Ignore input, and the warning count (FR-026 to FR-028, FR-034, FR-048)."""

from collections.abc import Callable
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def open_fixture(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any, name: str
) -> Any:
    window.open_workflow(put_fixture(name))
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def card(editor: Any, index: int) -> Any:
    return editor.canvas.rows[editor.document.workflow.actions[index].id]


def notch(editor: Any, index: int) -> tuple[bool, str, str]:
    row = card(editor, index)
    return (
        row.notch.get_visible(),
        row.notch_label.get_label(),
        row.notch_icon.get_icon_name() or "",
    )


def test_the_first_card_has_no_notch_and_a_mismatch_shows_a_warning(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any
) -> None:
    editor = open_fixture(window, put_fixture, wait_idle, "mismatch.json")
    assert notch(editor, 0)[0] is False
    visible, text, icon = notch(editor, 1)
    assert visible
    assert text == "Expects Files, gets URLs"
    assert icon == "dialog-warning-symbolic"
    assert card(editor, 1).notch.has_css_class("warning")
    # Text and icon, never color alone: the warning is also in the card's description.
    assert "Expects Files, gets URLs" in card(editor, 1).view.accessible_description
    # A normal notch has the text of the kind and no warning style.
    visible, text, icon = notch(editor, 2)
    assert visible
    assert text == "Files"
    assert notch(editor, 3)[1] == "Expects Files, gets nothing"
    assert not card(editor, 2).notch.has_css_class("warning")


def test_notch_texts_of_the_notches_fixture(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any
) -> None:
    editor = open_fixture(window, put_fixture, wait_idle, "notches.json")
    assert notch(editor, 0)[0] is False
    assert notch(editor, 1)[1] == "Text to Files"
    assert card(editor, 1).notch.has_css_class("converted")
    assert notch(editor, 2)[1] == "Input ignored"  # Move to Trash has Ignore input on
    assert notch(editor, 3)[0] is False  # Get Specified Files makes its own list
    assert not card(editor, 0).ignore_input.get_visible()  # Emit Text accepts no input


def test_a_disabled_card_is_dimmed_and_the_notch_below_compares_across_it(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any
) -> None:
    editor = open_fixture(window, put_fixture, wait_idle, "notches.json")
    disabled = card(editor, 4)
    assert disabled.has_css_class("disabled-card")
    assert disabled.status_label.get_label() == "Disabled"
    assert notch(editor, 4)[0] is False
    # Card 5 compares with card 3 (Files), skipping the disabled Emit Text.
    assert notch(editor, 5)[1] == "Files"


def test_ignore_input_in_options_changes_the_notch(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any
) -> None:
    editor = open_fixture(window, put_fixture, wait_idle, "mismatch.json")
    row = card(editor, 1)
    assert row.ignore_input.get_visible()
    row.ignore_input.set_active(True)
    assert wait_idle(lambda: "ignored" in notch(editor, 1)[1].lower())
    assert notch(editor, 1)[1] == "Input ignored"
    assert not card(editor, 1).notch.has_css_class("warning")
    row.ignore_input.set_active(False)
    assert wait_idle(lambda: notch(editor, 1)[1] == "Expects Files, gets URLs")


def test_the_status_line_counts_warnings_and_jumps_to_the_first(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any, find: Any
) -> None:
    editor = open_fixture(window, put_fixture, wait_idle, "mismatch.json")
    button = find(editor, "warning-count")
    assert button.get_visible()
    assert button.get_label() == "2 warnings"
    first = next(c for c in editor.model.cards if c.warnings)
    editor.model.select(None)
    button.emit("clicked")
    assert editor.model.selected == first.action_id
    assert wait_idle(lambda: card(editor, 1).is_selected())


def test_the_count_clears_when_the_problem_is_fixed(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any, find: Any
) -> None:
    editor = open_fixture(window, put_fixture, wait_idle, "mismatch.json")
    card(editor, 1).ignore_input.set_active(True)
    assert wait_idle(lambda: find(editor, "warning-count").get_label() == "1 warning")
    card(editor, 3).ignore_input.set_active(True)
    assert wait_idle(lambda: not find(editor, "warning-count").get_visible())


def test_run_is_blocked_on_a_mismatch(
    window: Any,
    put_fixture: Callable[[str], str],
    wait_idle: Any,
    store: Any,
) -> None:
    workflow_id = put_fixture("mismatch.json")
    store.set_trust(
        workflow_id
    )  # imported workflows start untrusted and Run would open the review
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    shown: list[str] = []
    window.toast = shown.append
    editor.activate_action("win.run", None)
    assert wait_idle(lambda: bool(shown))
    assert shown[0].startswith("Not run.")
    assert editor.session.state.value == "idle"
    assert store.runs.list(editor.document.workflow.id) == []
    assert editor.model.selected == editor.model.cards[1].action_id
