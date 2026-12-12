"""Startup repairs missing desktop entries and drops stale owned files."""

from collections.abc import Iterator
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler import triggers
from bazzite_scheduler.engine.model import WorkflowType
from bazzite_scheduler.storage.owned_files import marker_line, owner_of
from bazzite_scheduler.triggers.desktop_entries import EntryFolders
from bazzite_scheduler.triggers.desktop_sync import sync
from tests.unit.builders import make_workflow, new_id


def test_startup_reconciles_desktop_entries_once(
    store: Any, make_app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    workflow = make_workflow(type=WorkflowType.QUICK_ACTION)
    store.save(workflow)
    scripts = EntryFolders.defaults().files

    assert not sync([workflow]).problems
    (scripts / workflow.name).unlink()
    stray = scripts / "Removed"
    stray.write_text(marker_line(new_id()))
    foreign = scripts / "Other"
    foreign.write_text("Keep me")
    calls = []
    sync_all = triggers.sync_all

    def track(workflows: Any, only: str | None = None) -> list[triggers.SyncProblem]:
        calls.append(only)
        return sync_all(workflows, only)

    monkeypatch.setattr(triggers, "sync_all", track)
    app = make_app()
    app.syncer.wait()
    assert calls == [None]
    assert owner_of(scripts / workflow.name) == workflow.id
    assert not stray.exists()
    assert foreign.read_text() == "Keep me"


def buttons(widget: Any) -> Iterator[Any]:
    from gi.repository import Gtk

    if isinstance(widget, Gtk.Button):
        yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from buttons(child)
        child = child.get_next_sibling()


def test_preferences_removes_only_owned_entries(
    app: Any, window: Any, wait_idle: Any, store: Any
) -> None:
    folders = EntryFolders.defaults()
    quick = make_workflow(type=WorkflowType.QUICK_ACTION)
    launcher = make_workflow(type=WorkflowType.APPLICATION)
    store.save(quick)
    store.save(launcher)
    app.syncer.sync_triggers(None)
    app.syncer.wait()
    for folder in (folders.files, folders.dolphin, folders.launcher):
        assert any(owner_of(path) for path in folder.iterdir())
        (folder / "Other").write_text("Keep me")
    app.activate_action("preferences", None)
    assert wait_idle(lambda: window.get_visible_dialog() is not None)
    dialog = window.get_visible_dialog()
    next(b for b in buttons(dialog) if b.get_label() == "Remove…").emit("clicked")
    assert wait_idle(lambda: window.get_visible_dialog() != dialog)
    prompt = window.get_visible_dialog()
    assert prompt.get_default_response() == "cancel"
    next(b for b in buttons(prompt) if b.has_css_class("destructive-action")).emit(
        "clicked"
    )
    app.syncer.wait()
    for folder in (folders.files, folders.dolphin, folders.launcher):
        assert not any(owner_of(path) for path in folder.iterdir())
        assert (folder / "Other").read_text() == "Keep me"
    assert {row.id for row in store.list()} == {quick.id, launcher.id}
