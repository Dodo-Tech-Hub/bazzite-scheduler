"""US8: accessible names of the controls in contracts/ui-map.md and the state texts of cards (FR-067, FR-069).

GTK_A11Y=none hides accessible state from AT-SPI, so `accessible` (conftest) returns what `update_property` was given.
"""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def open_editor(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any, name: str
) -> Any:
    window.open_workflow(put_fixture(name))
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def test_header_and_library_controls_have_names(
    window: Any, put_fixture: Any, wait_idle: Any, accessible: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    assert accessible(editor.library_toggle)["label"] == "Show Library"
    assert accessible(editor.menu_button)["label"] == "Main Menu"
    assert accessible(editor.name_label)["label"] == "Workflow Name"
    assert accessible(editor.library.categories)["label"] == "Categories"
    assert accessible(editor.library.items)["label"] == "Actions"
    assert accessible(editor.library.search)["label"] == "Search Actions"
    assert accessible(editor.status.toggle)["label"] == "Show Log Pane"
    assert accessible(editor.log_pane.selector)["label"] == "Shown Run"
    assert accessible(editor.log_pane.view)["label"] == "Run Log"
    assert accessible(editor.canvas.cards)["label"] == "Cards"
    assert accessible(editor.status)["label"] == editor.status.label.get_label()


def test_the_start_view_controls_have_names(
    window: Any, put_fixture: Any, wait_idle: Any, accessible: Any
) -> None:
    workflow_id = put_fixture("two-card.json")
    window.start_page.refresh(True)
    wait_idle()
    row = window.start_page.row_for(workflow_id)
    assert row is not None
    assert accessible(row)["label"].startswith(row.start_row.name)
    assert accessible(row.menu_button)["label"] == (
        f"Workflow Menu for {row.start_row.name}"
    )
    assert accessible(window.start_page.search_toggle)["label"] == "Search Workflows"


def test_card_controls_and_rows_take_their_text_from_the_card_view(
    window: Any, put_fixture: Any, wait_idle: Any, accessible: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    wait_idle()
    views = editor.model.cards
    assert len(views) == 3
    for view in views:
        row = editor.canvas.rows[view.action_id]
        assert accessible(row)["label"] == view.accessible_label
        assert accessible(row)["description"] == view.accessible_description
        assert view.accessible_label and view.accessible_description
        assert accessible(row.menu_button)["label"] == f"Menu for {view.title}"
        assert accessible(row.remove_button)["label"] == f"Remove {view.title}"
        verb = "Expand" if view.collapsed else "Collapse"
        assert accessible(row.collapse)["label"] == f"{verb} {view.title}"
    # The position is part of the label (FR-067).
    assert "Step 1 of 3" in views[0].accessible_label


def test_every_card_status_shows_an_icon_and_a_text(
    window: Any, put_fixture: Any, wait_idle: Any, accessible: Any
) -> None:
    from bazzite_scheduler.ui.model.canvas import CardStatus

    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    view = editor.model.cards[0]
    row = editor.canvas.rows[view.action_id]
    for status in CardStatus:
        text = f"State {status.value}"
        row.update(replace(view, status=status, status_text=text))
        shown = row.spinner.get_visible() or row.status_icon.get_visible()
        if status is CardStatus.READY:
            # Nothing to say about a card that is simply ready: no icon, no text.
            assert not shown and not row.status_label.get_label()
            continue
        assert shown, status
        assert row.status_label.get_label() == text
        assert accessible(row.status_icon)["label"] == text


def test_a_problem_is_announced_when_the_field_loses_focus(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.contract import FieldType, SettingField
    from bazzite_scheduler.ui.setting_rows import SettingRow

    said: list[str] = []
    window.announce = said.append
    field = SettingField(key="v", label="Name", type=FieldType.TEXT, default="")
    secret = SettingField(
        key="p", label="Token", type=FieldType.TEXT, default="", secret=True
    )
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    rows = _setting_rows(editor)
    assert rows
    row = rows[0]
    row.field = field
    row.set_problem("Must not be empty")
    row._announce_problem()
    assert said == ["Name: Must not be empty"]
    row.field = secret
    row._announce_problem()
    assert said == ["Name: Must not be empty"]
    assert isinstance(row, SettingRow)


def _setting_rows(editor: Any) -> list[Any]:
    found: list[Any] = []
    for card in editor.canvas.rows.values():
        found.extend(getattr(card, "_setting_rows", {}).values())
    return found


def test_the_shortcuts_dialog_lists_every_shortcut_of_fr_066(
    window: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.ui.window import SHORTCUTS

    titles = {t for _s, items in SHORTCUTS for t, _a in items}
    for expected in (
        "New Workflow",
        "Import",
        "Search Library",
        "Show or Hide Library",
        "Show or Hide Log Pane",
        "Run",
        "Step",
        "Stop",
        "Undo",
        "Redo",
        "Duplicate Card",
        "Remove Card",
        "Move Card Up",
        "Move Card Down",
        "Rename Card",
        "Back to Workflows",
    ):
        assert expected in titles
    from gi.repository import Adw

    window.get_application().activate_action("shortcuts", None)
    wait_idle()
    assert isinstance(window.shortcuts_dialog, Adw.ShortcutsDialog)
    assert window.get_application().get_accels_for_action("app.shortcuts")
    window.shortcuts_dialog.close()


def test_each_category_row_is_an_icon_with_the_category_as_tooltip_and_name(
    window: Any, put_fixture: Any, wait_idle: Any, accessible: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    rows = []
    row = editor.library.categories.get_first_child()
    while row is not None:
        rows.append(row)
        row = row.get_next_sibling()
    assert rows
    for row in rows:
        assert row.get_tooltip_text() == row.category
        assert accessible(row)["label"] == row.category
