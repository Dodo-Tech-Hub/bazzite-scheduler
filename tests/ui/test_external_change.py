"""R10, R21: the file changed under an open workflow."""

from dataclasses import replace
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def open_editor(window: Any, put_fixture: Any, wait_idle: Any) -> Any:
    window.open_workflow(put_fixture("two-card.json"))
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def test_a_changed_file_reloads_with_a_toast_and_empty_undo(
    window: Any, put_fixture: Any, store: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle)
    workflow_id = editor.document.workflow.id
    store.save(replace(store.load(workflow_id), name="From Outside"))
    assert wait_idle(lambda: editor.document.workflow.name == "From Outside")
    assert window.last_toast.get_title() == "Workflow changed on disk and was reloaded"
    assert not editor.can_undo


def test_unsaved_edits_take_only_trust_and_enabled_from_disk(
    window: Any, put_fixture: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust
    from bazzite_scheduler.ui.model.document import RenameWorkflow

    editor = open_editor(window, put_fixture, wait_idle)
    workflow_id = editor.document.workflow.id
    editor.document.apply(RenameWorkflow("Mine"))
    on_disk = store.load(workflow_id)
    store.save(replace(on_disk, name="Theirs", trust=Trust.TRUSTED))
    editor.autosave.check_disk()
    assert editor.document.workflow.name == "Mine"
    assert editor.document.workflow.trust is Trust.TRUSTED
    assert editor.document.dirty
