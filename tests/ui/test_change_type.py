"""US8 Convert To: win.change-type, the picker, and what a change keeps (FR-014)."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


@pytest.fixture
def two_types() -> Iterator[Any]:
    """Append a test-only type to TYPES; the manual workflow can then be converted to it."""
    from bazzite_scheduler.engine.model import WorkflowType
    from bazzite_scheduler.ui.types import MANUAL, TYPES, TypeSupport

    extra = TypeSupport(
        type=WorkflowType.EVENT,
        title="Test Event",
        icon_name=MANUAL.icon_name,
        tile_summary="A test type.",
        tile_description="Only for tests.",
    )
    TYPES.append(extra)
    yield extra
    TYPES.remove(extra)


def open_editor(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any, name: str
) -> Any:
    window.open_workflow(put_fixture(name))
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def test_change_type_is_off_with_a_single_type(
    window: Any, put_fixture: Any, wait_idle: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bazzite_scheduler.ui import window as window_module
    from bazzite_scheduler.ui.types import MANUAL

    monkeypatch.setattr(window_module, "TYPES", [MANUAL])
    open_editor(window, put_fixture, wait_idle, "two-card.json")
    assert not window.change_type_action.get_enabled()


def test_the_picker_opens_preselected_and_change_keeps_cards_and_variables(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any, two_types: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    window._sync_actions()
    synced: list[str | None] = []
    window._sync = synced.append
    editor.autosave._sync = synced.append
    before = editor.document.workflow
    window.activate_action("win.change-type", None)
    picker = window.type_picker
    assert picker.selected.type == before.type
    assert picker.tiles[before.type].get_active()
    picker.tiles[two_types.type].set_active(True)
    picker.create()
    assert wait_idle(lambda: editor.document.workflow.type == two_types.type)
    after = editor.document.workflow
    assert after.actions == before.actions and after.variables == before.variables
    # Flushed to disk, and the triggers were synced for this workflow.
    assert store.load(after.id).type == two_types.type
    assert after.id in synced
    assert editor.type_label.get_label() == "Test Event"


def test_an_untrusted_workflow_stays_untrusted(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any, two_types: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust

    editor = open_editor(window, put_fixture, wait_idle, "untrusted.json")
    window._sync_actions()
    window.change_type(two_types.type)
    assert editor.document.workflow.trust is Trust.UNTRUSTED
    assert store.load(editor.document.workflow.id).trust is Trust.UNTRUSTED
    assert editor.untrusted


def test_the_canvas_header_follows_a_change_of_type_and_its_undo(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    from gi.repository import Gtk

    from bazzite_scheduler.engine.model import WorkflowType
    from bazzite_scheduler.ui.types import MANUAL, TYPES, TypeSupport

    extra = TypeSupport(
        type=WorkflowType.EVENT,
        title="Test Event",
        icon_name=MANUAL.icon_name,
        tile_summary="A test type.",
        tile_description="Only for tests.",
        header=lambda _context: Gtk.Label(label="event header"),
    )
    TYPES.append(extra)
    try:
        editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
        slot = editor.canvas.header_slot
        assert slot.get_first_child() is None
        window.change_type(extra.type)
        wait_idle()
        assert slot.get_first_child().get_label() == "event header"
        editor.document.undo()
        wait_idle()
        assert slot.get_first_child() is None
    finally:
        TYPES.remove(extra)
