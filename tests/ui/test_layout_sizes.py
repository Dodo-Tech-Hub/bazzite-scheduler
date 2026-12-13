"""US8: the narrow layout, the short window, and the shortcuts of FR-066 (FR-071, FR-072)."""

from collections.abc import Callable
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


def resize(window: Any, wait_idle: Any, width: int, height: int) -> None:
    window.set_default_size(width, height)
    assert wait_idle(
        lambda: window.get_width() == width and window.get_height() == height
    ), (window.get_width(), window.get_height())
    wait_idle()


def test_the_library_is_an_overlay_hidden_by_default_at_600_px(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    resize(window, wait_idle, 600, 700)
    assert wait_idle(lambda: editor.narrow)
    assert editor.multi_layout.get_layout_name() == "narrow"
    assert not editor.library_shown
    assert not editor.library_toggle.get_active()
    editor.library_toggle.set_active(True)
    assert editor.split.get_show_sidebar()
    # Adding an action closes the overlay (FR-071).
    assert editor.add_action("test.emit-text")
    assert not editor.split.get_show_sidebar()
    assert not editor.library_toggle.get_active()
    # Back to wide: the remembered Paned layout and visibility return.
    resize(window, wait_idle, 1000, 700)
    assert wait_idle(lambda: not editor.narrow)
    assert editor.multi_layout.get_layout_name() == "wide"
    assert editor.library_shown


def test_closing_the_overlay_from_outside_keeps_the_toggle_in_step(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    resize(window, wait_idle, 600, 700)
    assert wait_idle(lambda: editor.narrow)
    window.activate_action("win.toggle-library", None)
    assert editor.split.get_show_sidebar() and editor.library_toggle.get_active()
    editor.split.set_show_sidebar(False)
    assert not editor.library_toggle.get_active()


def test_a_new_editor_starts_in_the_current_layout(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    resize(window, wait_idle, 600, 700)
    assert wait_idle(lambda: window.narrow)
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    assert editor.narrow and not editor.library_shown


def test_ctrl_f_opens_and_focuses_the_library_search_when_narrow(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    resize(window, wait_idle, 600, 700)
    assert wait_idle(lambda: editor.narrow)
    window.activate_action("win.search-library", None)
    assert editor.split.get_show_sidebar()
    assert wait_idle(
        lambda: (
            editor.library.search.has_focus()
            or editor.library.search.get_focus_child() is not None
        )
    )


def test_the_bottom_pane_collapses_to_the_status_line_in_a_short_window(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    editor.set_bottom_pane_shown(True)
    resize(window, wait_idle, 1000, 540)
    assert wait_idle(lambda: editor.short)
    assert not editor.bottom.get_visible()
    # The status line stays, and its toggle opens the pane on demand.
    assert editor.status.get_visible()
    editor.status.toggle.set_active(True)
    assert editor.bottom.get_visible()
    editor.status.toggle.set_active(False)
    resize(window, wait_idle, 1000, 700)
    assert wait_idle(lambda: not editor.short)
    assert not editor.bottom.get_visible()  # the user closed it
    editor.set_bottom_pane_shown(True)
    assert editor.bottom.get_visible()


def test_the_shortcut_keys_are_bound_to_their_actions(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    from gi.repository import Gtk

    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    app = window.get_application()
    expected = {
        "app.new": "<Control>n",
        "app.import": "<Control>o",
        "app.shortcuts": "<Control>question",
        "win.back": "<Alt>Left",
        "win.run": "<Control>r",
        "win.step": "<Control><Shift>r",
        "win.stop": "<Control>period",
        "win.undo": "<Control>z",
        "win.redo": "<Control><Shift>z",
        "win.toggle-bottom-pane": "<Control>j",
        "win.toggle-library": "F9",
        "win.search-library": "<Control>f",
    }
    for action, accel in expected.items():
        assert [
            Gtk.accelerator_parse(a) for a in app.get_accels_for_action(action)
        ] == [Gtk.accelerator_parse(accel)], action
    # Ctrl+F is the one window shortcut with its own action.
    assert editor.library.search is not None
    assert window.lookup_action("search-library") is not None
    keys = {
        "duplicate": "<Control>d",
        "remove": "Delete",
        "move-up": "<Alt>Up",
        "move-down": "<Alt>Down",
        "rename": "F2",
    }
    for name in keys:
        assert name in editor.canvas.card_actions


def test_the_type_picker_fits_a_short_window(window: Any, wait_idle: Any) -> None:
    from bazzite_scheduler.ui.type_picker import TypePicker

    resize(window, wait_idle, 600, 480)
    picker = TypePicker(lambda _type: None)
    picker.present(window)
    assert wait_idle(lambda: picker.create_button.get_mapped())
    wait_idle()
    # A child taller than the window is cut off, with its buttons.
    assert picker.get_child().get_height() <= window.get_height()
    picker.force_close()
