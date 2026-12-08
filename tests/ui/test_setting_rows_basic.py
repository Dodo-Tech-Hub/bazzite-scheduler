"""US1.2 settings: the single-value rows edit the document, show help and problems, and lock while read only (FR-031, FR-033, FR-051)."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from tests.ui.harness import make_row, setting


def option_list(count: int) -> Any:
    from bazzite_scheduler.engine.contract import Option

    return tuple(Option(f"v{i}", f"Option {i}") for i in range(count))


def test_text_row_writes_merged_text_edits_and_ends_the_merge_on_leave() -> None:
    row, state = make_row(setting("text", help="Say it."), "a")
    assert row.row.get_text() == "a" and row.help_shown == "Say it."
    row.row.set_text("ab")
    assert state.sets[-1] == ("ab", True)
    count = len(state.sets)
    row.refresh()
    assert len(state.sets) == count  # showing a value never writes
    assert not row.row.get_delegate().get_enable_undo()


def test_secret_text_is_a_password_row() -> None:
    from gi.repository import Adw

    row, _ = make_row(setting("text", secret=True), "")
    assert isinstance(row.row, Adw.PasswordEntryRow)


def test_multiline_and_script_use_a_text_view_without_undo() -> None:
    row, state = make_row(setting("multiline_text", help="Lines."), "x")
    buffer = row.view.get_buffer()
    assert not buffer.get_enable_undo() and not row.view.get_monospace()
    buffer.set_text("x\ny")
    assert state.sets[-1] == ("x\ny", True)
    script, _ = make_row(setting("script"), "")
    assert script.view.get_monospace()


def test_command_row_is_monospace() -> None:
    row, state = make_row(setting("command"), "")
    assert row.row.has_css_class("monospace")
    row.row.set_text("ls")
    assert state.sets[-1] == ("ls", True)


def test_number_row_keeps_bounds_unit_and_integer_type() -> None:
    row, state = make_row(
        setting(
            "number", minimum=1, maximum=600, unit="seconds", integer=True, default=10
        ),
        10,
    )
    assert (
        row.row.get_adjustment().get_lower() == 1
        and row.row.get_adjustment().get_upper() == 600
    )
    assert row.row.get_digits() == 0 and row.help_shown == "seconds"
    row.row.set_value(30)
    assert state.sets[-1] == (30, False) and isinstance(state.sets[-1][0], int)
    decimal, dstate = make_row(setting("number", default=1.5), 1.5)
    decimal.row.set_value(2.25)
    assert dstate.sets[-1] == (2.25, False)


def test_switch_row_follows_and_writes() -> None:
    row, state = make_row(setting("switch", default=False), False)
    row.row.set_active(True)
    assert state.sets == [(True, False)]


def test_choice_with_up_to_five_options_is_an_inline_toggle_group() -> None:
    from gi.repository import Adw

    row, state = make_row(setting("choice", options=option_list(3), default="v0"), "v0")
    assert (
        isinstance(row.group, Adw.ToggleGroup) and row.group.get_active_name() == "v0"
    )
    row.group.set_active_name("v2")
    assert state.sets == [("v2", False)]


def test_choice_with_six_options_is_a_dropdown() -> None:
    from gi.repository import Adw

    row, state = make_row(setting("choice", options=option_list(6), default="v0"), "v0")
    assert isinstance(row.row, Adw.ComboRow) and row.row.get_selected() == 0
    row.row.set_selected(4)
    assert state.sets == [("v4", False)]


@pytest.mark.parametrize(
    "kind",
    ["text", "multiline_text", "script", "command", "number", "switch", "choice"],
)
def test_a_problem_gets_the_error_class_and_text_and_clears(kind: str) -> None:
    extra: dict[str, Any] = (
        {"options": option_list(2), "default": "v0"} if kind == "choice" else {}
    )
    row, _ = make_row(
        setting(kind, **extra),
        extra.get("default", "" if kind not in ("number",) else 0),
    )
    row.set_problem("Needs a value.")
    assert row.row.has_css_class("error")
    assert (
        row.error_label.get_visible()
        and row.error_label.get_label() == "Needs a value."
    )
    row.set_problem(None)
    assert not row.row.has_css_class("error") and not row.error_label.get_visible()


def test_a_read_only_canvas_makes_rows_insensitive() -> None:
    row, _ = make_row(setting("text"), "")
    assert row.row.is_sensitive()
    row.set_editable(False)
    assert not row.row.is_sensitive()
    row.set_editable(True)
    assert row.row.is_sensitive()
