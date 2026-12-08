"""US5 and SC-008: an imported workflow is reviewed before it runs, and trust is never granted by an edit, an import, or an undo (FR-056 to FR-060)."""

import uuid
from dataclasses import replace
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler import triggers


def untrusted(store: Any, *texts: str, name: str = "Imported") -> str:
    """A stored untrusted workflow of Emit Text actions (they run nothing on the host)."""
    from bazzite_scheduler.engine.model import Action, Trust, Workflow

    workflow = Workflow(
        id=str(uuid.uuid4()),
        name=name,
        trust=Trust.UNTRUSTED,
        actions=tuple(
            Action(
                id=str(uuid.uuid4()),
                definition="test.emit-text",
                settings={"text": text},
            )
            for text in texts
        ),
    )
    store.save(workflow)
    return workflow.id


def open_editor(window: Any, workflow_id: str, wait_idle: Any) -> Any:
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def labels(widget: Any) -> list[Any]:
    from gi.repository import Gtk

    found = [widget] if isinstance(widget, Gtk.Label) else []
    child = widget.get_first_child()
    while child is not None:
        found.extend(labels(child))
        child = child.get_next_sibling()
    return found


def dialog_texts(dialog: Any) -> list[str]:
    return [label.get_label() for label in labels(dialog.get_child())]


@pytest.fixture
def sync_calls(monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    calls: list[str | None] = []

    def fake(workflows: Any, only: str | None = None) -> list[Any]:
        calls.append(only)
        return []

    monkeypatch.setattr(triggers, "sync_all", fake)
    return calls


def test_an_imported_workflow_shows_the_banner_with_a_review_button(
    window: Any, put_fixture: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    editor = open_editor(window, put_fixture("untrusted.json"), wait_idle)
    banner = find(editor, "untrusted-banner")
    assert banner.get_revealed()
    assert banner.get_title() == (
        "This workflow came from a file. Review what it does before it runs."
    )
    assert banner.get_button_label() == "Review"
    assert window.review_action.get_enabled()


def test_a_trusted_workflow_has_no_banner(
    window: Any, put_fixture: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    workflow_id = put_fixture("untrusted.json")
    store.set_trust(workflow_id)
    editor = open_editor(window, workflow_id, wait_idle)
    assert not find(editor, "untrusted-banner").get_revealed()
    assert not window.review_action.get_enabled()


@pytest.mark.parametrize("action", ["win.run", "win.step"])
def test_run_and_step_open_the_review_instead_of_running(
    window: Any, store: Any, wait_idle: Any, action: str
) -> None:
    workflow_id = untrusted(store, "one", "two")
    editor = open_editor(window, workflow_id, wait_idle)
    editor.activate_action(action, None)
    wait_idle()
    assert editor.review_dialog is not None
    assert editor.review_dialog.trust_button.get_label() == "Trust and Run"
    assert editor.session.state.value == "idle"
    assert store.runs.list(workflow_id) == []


def test_the_dialog_lists_script_text_paths_and_the_callouts(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture("untrusted.json"), wait_idle)
    editor.activate_action("win.run", None)
    wait_idle()
    dialog = editor.review_dialog
    assert dialog is not None and dialog.get_name() == "review"
    texts = dialog_texts(dialog)
    assert "echo known script text" in texts
    assert "/tmp/untrusted-a" in texts
    assert "Deletes permanently" in texts
    assert "Runs on the host" in texts
    assert "Runs when you press Run or from the command line." in texts
    script = next(
        label
        for label in labels(dialog.get_child())
        if label.get_label() == "echo known script text"
    )
    assert script.has_css_class("monospace")
    assert [g.get_title() for g in dialog.groups] == [
        "Step 1: Get Specified Files",
        "Step 2: Run Shell Script",
        "Step 3: Move to Trash",
    ]
    assert dialog.cancel_button.get_label() == "Cancel"


def test_cancel_leaves_the_workflow_untrusted_and_runs_nothing(
    window: Any, store: Any, wait_idle: Any, sync_calls: list[Any]
) -> None:
    from bazzite_scheduler.engine.model import Trust

    workflow_id = untrusted(store, "one")
    editor = open_editor(window, workflow_id, wait_idle)
    editor.activate_action("win.run", None)
    wait_idle()
    editor.review_dialog.cancel_button.emit("clicked")
    assert wait_idle(lambda: editor.review_dialog is None)
    assert store.load(workflow_id).trust is Trust.UNTRUSTED
    assert editor.document.workflow.trust is Trust.UNTRUSTED
    assert editor.session.state.value == "idle"
    assert store.runs.list(workflow_id) == []
    assert workflow_id not in sync_calls


def test_trust_and_run_marks_trusted_syncs_triggers_and_runs(
    window: Any, store: Any, wait_idle: Any, find: Any, sync_calls: list[Any], app: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust

    workflow_id = untrusted(store, "one", "two")
    editor = open_editor(window, workflow_id, wait_idle)
    editor.activate_action("win.run", None)
    wait_idle()
    editor.review_dialog.trust_button.emit("clicked")
    assert wait_idle(lambda: editor.session.finished, seconds=10)
    assert store.load(workflow_id).trust is Trust.TRUSTED
    assert editor.document.workflow.trust is Trust.TRUSTED
    assert not find(editor, "untrusted-banner").get_revealed()
    records = store.runs.list(workflow_id)
    assert [r.result.value for r in records] == ["succeeded"]
    app.syncer.wait()
    assert workflow_id in sync_calls


def test_the_banner_button_offers_only_trust(
    window: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust

    workflow_id = untrusted(store, "one")
    editor = open_editor(window, workflow_id, wait_idle)
    window.activate_action("win.review", None)
    wait_idle()
    dialog = editor.review_dialog
    assert dialog is not None
    assert dialog.trust_button.get_label() == "Trust"
    dialog.trust_button.emit("clicked")
    assert wait_idle(lambda: editor.document.workflow.trust is Trust.TRUSTED)
    assert store.load(workflow_id).trust is Trust.TRUSTED
    # Trusting does not run anything.
    wait_idle()
    assert editor.session.state.value == "idle"
    assert store.runs.list(workflow_id) == []
    assert not find(editor, "untrusted-banner").get_revealed()
    assert not window.review_action.get_enabled()


def test_editing_keeps_the_workflow_untrusted(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust
    from bazzite_scheduler.ui.model.document import (
        DuplicateAction,
        RenameAction,
        RenameWorkflow,
        SetSetting,
    )

    workflow_id = untrusted(store, "one", "two")
    editor = open_editor(window, workflow_id, wait_idle)
    first = editor.document.workflow.actions[0].id
    for edit in (
        SetSetting(first, "text", "changed"),
        RenameAction(first, "Named"),
        DuplicateAction(first),
        RenameWorkflow("Renamed"),
    ):
        editor.document.apply(edit)
    assert editor.add_action("test.emit-text")
    assert editor.autosave.flush()
    assert store.load(workflow_id).trust is Trust.UNTRUSTED
    while editor.document.can_undo:
        editor.document.undo()
    while editor.document.can_redo:
        editor.document.redo()
    assert editor.autosave.flush()
    assert store.load(workflow_id).trust is Trust.UNTRUSTED
    assert editor.document.workflow.trust is Trust.UNTRUSTED
    assert editor.banner.get_revealed()


def test_trusting_clears_the_undo_history(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust
    from bazzite_scheduler.ui.model.document import SetSetting

    workflow_id = untrusted(store, "one")
    editor = open_editor(window, workflow_id, wait_idle)
    action = editor.document.workflow.actions[0].id
    editor.document.apply(SetSetting(action, "text", "edited"))
    window.activate_action("win.review", None)
    wait_idle()
    editor.review_dialog.trust_button.emit("clicked")
    assert wait_idle(lambda: editor.document.workflow.trust is Trust.TRUSTED)
    # Undo would bring back content nobody reviewed while it stays trusted.
    assert not editor.document.can_undo
    assert not editor.document.can_redo
    editor.document.undo()
    assert editor.document.workflow.trust is Trust.TRUSTED
    assert editor.autosave.flush()
    assert store.load(workflow_id).trust is Trust.TRUSTED
    assert store.load(workflow_id).actions[0].settings["text"] == "edited"


def test_a_file_that_changed_under_the_dialog_is_not_trusted(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust

    workflow_id = untrusted(store, "one")
    editor = open_editor(window, workflow_id, wait_idle)
    shown: list[str] = []
    window.toast = shown.append
    window.activate_action("win.review", None)
    wait_idle()
    changed = store.load(workflow_id)
    store.save(replace(changed, name="Changed on disk"))
    editor.review_dialog.trust_button.emit("clicked")
    wait_idle()
    assert store.load(workflow_id).trust is Trust.UNTRUSTED
    assert editor.document.workflow.trust is Trust.UNTRUSTED
    assert any("changed on disk" in text for text in shown)


def test_the_bridge_refuses_to_start_an_untrusted_workflow(
    window: Any, store: Any, wait_idle: Any
) -> None:
    workflow_id = untrusted(store, "one")
    open_editor(window, workflow_id, wait_idle)
    assert window.bridge.needs_review(workflow_id)
    assert window.bridge.start(workflow_id) is False
    assert window.bridge.session(workflow_id).state.value == "idle"


def test_import_creates_no_trigger_and_syncs_nothing(
    window: Any,
    store: Any,
    wait_idle: Any,
    sync_calls: list[Any],
    app: Any,
) -> None:
    from bazzite_scheduler.engine.model import Trust
    from tests.ui.conftest import FIXTURES

    app.syncer.wait()
    sync_calls.clear()
    window.import_data((FIXTURES / "ui" / "untrusted.json").read_bytes())
    assert wait_idle(lambda: window.editor is not None)
    workflow = window.editor.document.workflow
    assert workflow.trust is Trust.UNTRUSTED
    assert workflow.trigger.enabled is False
    assert store.load(workflow.id).trust is Trust.UNTRUSTED
    app.syncer.wait()
    assert sync_calls == []


def test_an_edit_saved_while_the_dialog_is_open_is_not_trusted(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust
    from bazzite_scheduler.ui.model.document import SetSetting

    workflow_id = untrusted(store, "one")
    editor = open_editor(window, workflow_id, wait_idle)
    shown: list[str] = []
    window.toast = shown.append
    window.activate_action("win.review", None)
    wait_idle()
    # The reviewed snapshot said "one"; this saved text was never reviewed.
    action = editor.document.workflow.actions[0].id
    editor.document.apply(SetSetting(action, "text", "sneaky"))
    assert editor.autosave.flush()
    editor.review_dialog.trust_button.emit("clicked")
    wait_idle()
    assert store.load(workflow_id).trust is Trust.UNTRUSTED
    assert any("changed" in text for text in shown)
