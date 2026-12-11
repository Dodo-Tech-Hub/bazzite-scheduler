"""The Folder Action tile opens an editor with the watch disabled."""

from typing import Any

import pytest

from bazzite_scheduler.engine.model import WorkflowType
from tests.ui.support import require_gtk
from tests.ui.test_new_workflow import open_picker

pytestmark = pytest.mark.ui
require_gtk()


def test_folder_action_tile(
    app: Any, window: Any, wait_idle: Any, find: Any, accessible: Any
) -> None:
    picker = open_picker(app, window, wait_idle)
    tile = find(picker, "type-tile-folder_action")
    assert (
        "Runs when files or folders are added to a folder." in accessible(tile)["label"]
    )
    tile.set_active(True)
    find(picker, "type-create").emit("clicked")
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    assert editor.document.workflow.type is WorkflowType.FOLDER_ACTION
    chooser = find(editor, "folder-choose")
    assert chooser.get_label() == "Choose folder"
    watch = find(editor, "folder-enabled")
    assert not watch.get_active()
    assert not watch.get_sensitive()
    assert watch.get_subtitle() == "Choose a folder first."
