"""US2.1 to US2.3: the start view lists, searches, and renames workflows (FR-001 to FR-006)."""

import shutil
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

FIXTURES = Path(__file__).parent.parent / "fixtures" / "workflows"


def make(store: Any, name: str, modified: str | None = None) -> str:
    from dataclasses import replace

    from bazzite_scheduler.engine.model import Workflow

    workflow = Workflow(id=str(uuid.uuid4()), name=name)
    store.save(workflow)
    if modified is not None:
        # save() stamps the time; push the file's `modified` back for ordering.
        path = store.path(workflow.id)
        path.write_text(
            path.read_text().replace(store.load(workflow.id).modified, modified)
        )
    return replace(workflow).id


def broken(store: Any, fixture: str) -> str:
    workflow_id = str(uuid.uuid4())
    store.root.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "invalid" / fixture, store.path(workflow_id))
    return workflow_id


def names(window: Any) -> list[str]:
    return [
        r.name_label.get_text()
        for r in window.start_page._row_widgets()
        if hasattr(r, "name_label")
    ]


def refresh(window: Any) -> None:
    window.start_page.refresh(True)


def test_the_empty_state_offers_new_and_import(window: Any, find: Any) -> None:
    empty = find(window, "workflows-empty")
    assert empty.get_parent().get_visible_child_name() == "empty"
    labels = []
    box = empty.get_child()
    child = box.get_first_child()
    while child is not None:
        labels.append(child.get_label())
        child = child.get_next_sibling()
    assert labels == ["New Workflow", "Import"]


def test_rows_are_newest_first(window: Any, store: Any) -> None:
    make(store, "Old", "2026-01-01T00:00:00.000Z")
    make(store, "New", "2026-06-01T00:00:00.000Z")
    refresh(window)
    assert names(window) == ["New", "Old"]


def test_search_ignores_case(window: Any, store: Any, wait_idle: Any) -> None:
    make(store, "Backup Photos")
    make(store, "Clean Downloads")
    refresh(window)
    window.start_page.search_entry.set_text("PHOTOS")
    assert wait_idle(lambda: names(window) == ["Backup Photos"])


def test_search_with_no_match_keeps_the_list_not_the_empty_state(
    window: Any, store: Any, wait_idle: Any
) -> None:
    make(store, "Backup Photos")
    refresh(window)
    window.start_page.search_entry.set_text("zzz")
    assert wait_idle(lambda: names(window) == [])
    assert window.start_page.stack.get_visible_child_name() == "list"


def test_row_text_and_accessible_name(
    window: Any, put_fixture: Callable[[str], str]
) -> None:
    from bazzite_scheduler.ui.start_page import row_label

    workflow_id = put_fixture("untrusted.json")
    refresh(window)
    row = window.start_page.row_for(workflow_id)
    label = row_label(row.start_row)
    assert label.endswith("Needs review")
    assert "Never run" in label
    assert row.start_row.type_title in label


def test_cannot_open_rows_offer_only_export_and_delete(window: Any, store: Any) -> None:
    newer = broken(store, "newer-version.json")
    invalid = broken(store, "not-json.json")
    refresh(window)
    from bazzite_scheduler.ui.start_page import row_label

    newer_row = window.start_page.row_for(newer)
    assert row_label(newer_row.start_row).endswith(
        "Cannot open: Made by a newer version of Bazzite Scheduler"
    )
    assert row_label(window.start_page.row_for(invalid).start_row).count("Cannot open")
    for workflow_id in (newer, invalid):
        row = window.start_page.row_for(workflow_id)
        group = row.actions
        assert not group.get_action_enabled("open")
        assert not group.get_action_enabled("rename")
        assert group.get_action_enabled("export")
        assert group.get_action_enabled("delete")
        assert not row.get_activatable()
        assert not row.name_label.get_editable()


def test_a_good_row_offers_every_action(window: Any, store: Any) -> None:
    workflow_id = make(store, "Good")
    refresh(window)
    group = window.start_page.row_for(workflow_id).actions
    for name in ("open", "rename", "export", "delete"):
        assert group.get_action_enabled(name)


def test_a_row_shows_running_when_a_run_is_active(
    window: Any, store: Any, app: Any
) -> None:
    workflow_id = make(store, "Busy")
    window.start_page._active = lambda wid: "run-1" if wid == workflow_id else None
    refresh(window)
    assert window.start_page.row_for(workflow_id).start_row.last_result == "running"


def test_the_poller_updates_the_rows(window: Any, store: Any) -> None:
    workflow_id = make(store, "Busy")
    refresh(window)
    assert window.start_page.row_for(workflow_id).start_row.last_result == "never_run"
    window.start_page._active = lambda wid: "run-1"
    window._poll()
    assert window.start_page.row_for(workflow_id).start_row.last_result == "running"
    assert window.poller is not None


def test_enter_opens_the_row(window: Any, store: Any, wait_idle: Any) -> None:
    workflow_id = make(store, "Open Me")
    refresh(window)
    row = window.start_page.row_for(workflow_id)
    window.start_page.list_box.emit("row-activated", row)
    assert wait_idle(lambda: window.editor is not None)
    assert window.editor.document.workflow.id == workflow_id


def test_rename_in_place_saves_and_resyncs(
    window: Any, store: Any, app: Any, wait_idle: Any
) -> None:
    workflow_id = make(store, "Before")
    refresh(window)
    row = window.start_page.row_for(workflow_id)
    row.activate_row("rename")
    assert wait_idle(row.name_label.get_editing)
    row.name_label.set_text("After")
    row.name_label.stop_editing(True)
    assert wait_idle(lambda: store.load(workflow_id).name == "After")
    assert names(window) == ["After"]


def test_a_blank_rename_becomes_untitled(
    window: Any, store: Any, wait_idle: Any
) -> None:
    workflow_id = make(store, "Before")
    refresh(window)
    row = window.start_page.row_for(workflow_id)
    row.activate_row("rename")
    row.name_label.set_text("   ")
    row.name_label.stop_editing(True)
    assert wait_idle(lambda: store.load(workflow_id).name == "Untitled Workflow")
