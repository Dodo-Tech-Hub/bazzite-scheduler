"""Exercise desktop entry changes in the editor with the isolated home fixture."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler.engine.model import Trust, WorkflowType
from bazzite_scheduler.storage.owned_files import owner_of
from bazzite_scheduler.triggers.desktop_entries import EntryFolders
from bazzite_scheduler.ui.model.document import RenameWorkflow
from tests.ui.conftest import FIXTURES


def test_save_convert_and_delete_update_desktop_entries(
    window: Any, app: Any, wait_idle: Any, store: Any
) -> None:
    folders = EntryFolders.defaults()
    window.create_workflow(WorkflowType.QUICK_ACTION)
    editor = window.editor
    workflow = editor.document.workflow
    name = f"bazzite-scheduler-{workflow.id}.desktop"
    dolphin = folders.dolphin / name
    launcher = folders.launcher / name
    script = folders.files / "List Input"
    app.syncer.wait()
    editor.document.apply(RenameWorkflow(script.name))
    assert not script.exists()
    assert editor.autosave.flush()
    assert app.syncer.wait(5)
    assert not (folders.files / workflow.name).exists()
    for path in (script, dolphin):
        assert owner_of(path) == workflow.id
        assert path.stat().st_mode & 0o777 == 0o700
    header = editor.canvas.desktop_header()
    header._progress.set_active(True)
    header._kind.set_selected(header._kinds.index("images"))
    assert editor.autosave.flush()
    app.syncer.wait()
    assert store.load(workflow.id).trigger.desktop["show_progress_window"]
    assert "MimeType=image/*;" in dolphin.read_text()
    header._managers["files"].set_active(True)
    assert editor.autosave.flush()
    app.syncer.wait()
    assert script.exists() and not dolphin.exists()

    window.change_type(WorkflowType.APPLICATION)
    app.syncer.wait()
    assert not script.exists() and not dolphin.exists()
    assert owner_of(launcher) == workflow.id
    assert "MimeType=" not in launcher.read_text()
    window.change_type(WorkflowType.MANUAL)
    app.syncer.wait()
    assert not launcher.exists()
    window.change_type(WorkflowType.QUICK_ACTION)
    app.syncer.wait()
    assert script.exists() and dolphin.exists()
    window.go_back()
    assert wait_idle(lambda: window.editor is None)
    window.delete_workflow(workflow.id)
    app.syncer.wait()
    assert not script.exists() and not dolphin.exists()


def test_import_waits_for_review_before_installing_entries(
    window: Any, app: Any, wait_idle: Any
) -> None:
    folders = EntryFolders.defaults()
    window.import_data((FIXTURES / "v1/quick-action-untrusted.json").read_bytes())
    editor = window.editor
    workflow = editor.document.workflow
    script = folders.files / workflow.name
    dolphin = folders.dolphin / f"bazzite-scheduler-{workflow.id}.desktop"
    app.syncer.wait()
    assert not script.exists() and not dolphin.exists()
    window.activate_action("win.review", None)
    wait_idle()
    editor.review_dialog.trust_button.emit("clicked")
    assert wait_idle(lambda: editor.document.workflow.trust is Trust.TRUSTED)
    app.syncer.wait()
    assert owner_of(script) == owner_of(dolphin) == workflow.id


@pytest.mark.parametrize("obstacle", ["file", "symlink", "read-only"])
def test_save_reports_entry_problem_and_retry_repairs_it(
    obstacle: str, window: Any, app: Any, store: Any, wait_idle: Any
) -> None:
    window.create_workflow(WorkflowType.QUICK_ACTION)
    editor = window.editor
    header = editor.canvas.desktop_header()
    app.syncer.wait()
    scripts = EntryFolders.defaults().files
    path = scripts / "New name"
    other = scripts / "Other"
    other.write_text("Keep me")
    if obstacle == "file":
        path.write_text("Foreign")
    elif obstacle == "symlink":
        path.symlink_to(other)
    else:
        scripts.chmod(0o500)
    try:
        editor.document.apply(RenameWorkflow(path.name))
        assert editor.autosave.flush()
        app.syncer.wait()
        assert store.load(editor.document.workflow.id).name == path.name
        assert wait_idle(header._retry.get_visible)
        assert "Not added to Files" in header._problems.get_text()
        assert other.read_text() == "Keep me"
        if obstacle == "file":
            assert path.read_text() == "Foreign"
        elif obstacle == "symlink":
            assert path.is_symlink()
        else:
            assert not path.exists()
    finally:
        scripts.chmod(0o700)
    path.unlink(missing_ok=True)
    header._retry.emit("clicked")
    assert wait_idle(lambda: not header._retry.get_visible())
    assert owner_of(path) == editor.document.workflow.id


def test_duplicate_name_in_the_header_matches_the_script(
    window: Any, app: Any, store: Any
) -> None:
    from tests.unit.builders import make_workflow

    name = "Resize Photos"
    store.save(make_workflow(type=WorkflowType.QUICK_ACTION, name=name))
    window.create_workflow(WorkflowType.QUICK_ACTION)
    editor = window.editor
    editor.document.apply(RenameWorkflow(name))
    assert editor.autosave.flush()
    app.syncer.wait()
    script = EntryFolders.defaults().files / "Resize Photos (2)"
    assert owner_of(script) == editor.document.workflow.id
    assert script.name in editor.canvas.desktop_header()._name.get_text()


def test_edits_do_not_read_the_stored_workflows_again(
    window: Any, app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bazzite_scheduler.ui import desktop_header_parts

    window.create_workflow(WorkflowType.QUICK_ACTION)
    app.syncer.wait()
    monkeypatch.setattr(desktop_header_parts, "WorkflowStore", None)
    window.editor.document.apply(RenameWorkflow("Renamed"))
    assert "Renamed" in window.editor.canvas.desktop_header()._name.get_text()
