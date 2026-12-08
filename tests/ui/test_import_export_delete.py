"""US2.4 to US2.6: Export, Import, and Delete (FR-007 to FR-009)."""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

FIXTURES = Path(__file__).parent.parent / "fixtures" / "workflows"


def save(store: Any, name: str = "Backup", **fields: Any) -> str:
    from bazzite_scheduler.engine.model import Action, Variable, Workflow

    workflow = Workflow(
        id=str(uuid.uuid4()),
        name=name,
        actions=(
            Action(
                id=str(uuid.uuid4()),
                definition="test.emit-text",
                settings={"text": "hi"},
            ),
        ),
        variables=(Variable(name="token", value="s3cret", secret=True),),
        **fields,
    )
    store.save(workflow)
    return workflow.id


def exported(window: Any) -> Any:
    """True once the async write ended: the window toasts "Workflow exported" in its callback, so the file is complete by then."""
    return lambda: (
        window.last_toast is not None
        and window.last_toast.get_title() == "Workflow exported"
    )


def test_export_writes_json_without_secrets_or_run_records(
    window: Any, store: Any, wait_idle: Any, tmp_path: Path
) -> None:
    from gi.repository import Gio

    from bazzite_scheduler.engine.model import Trigger
    from tests.unit.builders import make_record

    workflow_id = save(store)
    store.runs.create(make_record(workflow_id, trigger=Trigger.EDITOR))
    target = tmp_path / "Backup.json"
    window.write_export(workflow_id, Gio.File.new_for_path(str(target)))
    assert wait_idle(exported(window), 10.0)
    data = json.loads(target.read_text())
    assert data["id"] == workflow_id
    assert data["variables"][0]["value"] == ""
    assert "s3cret" not in target.read_text()
    assert not [k for k in data if "run" in k]


def test_export_of_a_file_that_cannot_open_is_the_raw_file(
    window: Any, store: Any, wait_idle: Any, tmp_path: Path
) -> None:
    from gi.repository import Gio

    workflow_id = str(uuid.uuid4())
    store.root.mkdir(parents=True, exist_ok=True)
    raw = (FIXTURES / "invalid" / "newer-version.json").read_bytes()
    store.path(workflow_id).write_bytes(raw)
    target = tmp_path / "raw.json"
    window.write_export(workflow_id, Gio.File.new_for_path(str(target)))
    assert wait_idle(
        lambda: (
            window.last_toast is not None
            and "secret values" in window.last_toast.get_title()
        ),
        10.0,
    )
    assert target.read_bytes() == raw
    assert target.stat().st_mode & 0o777 == 0o600


def test_import_adds_a_needs_review_workflow_and_opens_it(
    window: Any, store: Any, app: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust

    data = (FIXTURES / "ui" / "two-card.json").read_bytes()
    window.import_data(data)
    assert wait_idle(lambda: window.editor is not None)
    workflow = window.editor.document.workflow
    assert workflow.trust is Trust.UNTRUSTED
    assert workflow.trigger.enabled is False
    assert store.runs.list(workflow.id) == []
    assert store.load(workflow.id).trust is Trust.UNTRUSTED
    # Nothing ran: the session stays idle.
    assert window.bridge.session(workflow.id).state.value == "idle"


def test_import_gives_a_copy_a_new_id(window: Any, store: Any, wait_idle: Any) -> None:
    data = (FIXTURES / "ui" / "two-card.json").read_bytes()
    window.import_data(data)
    assert wait_idle(lambda: window.editor is not None)
    window.go_back()
    assert wait_idle(lambda: window.editor is None)
    window.import_data(data)
    assert wait_idle(lambda: window.editor is not None)
    assert len([s for s in store.list() if s.workflow]) == 2


def test_an_invalid_file_shows_a_toast_and_adds_nothing(
    window: Any, store: Any
) -> None:
    shown: list[str] = []
    window.toast = shown.append
    window.import_data(b"not json at all")
    window.import_data((FIXTURES / "invalid" / "unknown-field.json").read_bytes())
    assert shown == ["The file is not a valid workflow"] * 2
    assert store.list() == []
    assert window.editor is None


def test_import_is_wired_to_ctrl_o(app: Any, window: Any) -> None:
    assert app.lookup_action("import") is not None
    assert "<Control>o" in app.get_accels_for_action("app.import")


def test_delete_asks_naming_the_workflow(
    window: Any, store: Any, wait_idle: Any
) -> None:
    workflow_id = save(store, "Precious")
    window.start_page.refresh(True)
    row = window.start_page.row_for(workflow_id)
    row.activate_row("delete")
    assert wait_idle(lambda: window.get_visible_dialog() is not None)
    dialog = window.get_visible_dialog()
    assert "Precious" in dialog.get_heading()
    assert "run history" in dialog.get_body()
    assert store.path(workflow_id).exists()
    dialog.close()


def test_delete_removes_the_file_run_records_and_triggers(
    window: Any, store: Any, app: Any, wait_idle: Any, monkeypatch: Any
) -> None:
    from bazzite_scheduler import triggers
    from tests.unit.builders import make_record

    calls: list[tuple[list[str], str | None]] = []

    def fake_sync(workflows: Any, only: str | None = None) -> list[Any]:
        calls.append(([w.id for w in workflows], only))
        return []

    monkeypatch.setattr(triggers, "sync_all", fake_sync)
    workflow_id = save(store, "Doomed")
    store.runs.create(make_record(workflow_id))
    window.start_page.refresh(True)
    window.start_page.row_for(workflow_id).activate_row("delete")
    assert wait_idle(lambda: window.get_visible_dialog() is not None)
    window.get_visible_dialog().emit("response", "delete")
    assert not store.path(workflow_id).exists()
    assert store.runs.list(workflow_id) == []
    app.syncer.wait()
    assert calls and calls[-1][1] == workflow_id and workflow_id not in calls[-1][0]
    assert window.start_page.row_for(workflow_id) is None


def test_cancel_keeps_the_workflow(window: Any, store: Any, wait_idle: Any) -> None:
    workflow_id = save(store)
    window.start_page.refresh(True)
    window.start_page.row_for(workflow_id).activate_row("delete")
    assert wait_idle(lambda: window.get_visible_dialog() is not None)
    window.get_visible_dialog().emit("response", "cancel")
    assert store.path(workflow_id).exists()
