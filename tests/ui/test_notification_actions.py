"""R22: app.show-run, app.stop-run, the running notification, and app.about (T176)."""

import uuid
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def test_show_run_opens_the_workflow_on_that_run(
    app: Any,
    put_fixture: Any,
    store: Any,
    wait_idle: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from gi.repository import GLib

    from bazzite_scheduler.engine.model import Trigger
    from bazzite_scheduler.ui import notifications
    from tests.unit.builders import make_record

    withdrawn: list[str] = []
    monkeypatch.setattr(
        notifications, "withdraw", lambda _app, key: withdrawn.append(key)
    )

    workflow_id = put_fixture("two-card.json")
    older = make_record(workflow_id, trigger=Trigger.COMMAND_LINE)
    app.store.runs.create(older)
    app.store.runs.create(make_record(workflow_id, trigger=Trigger.SCHEDULE))
    app.activate_action("show-run", GLib.Variant("s", f"{workflow_id}/{older.run_id}"))
    assert wait_idle(lambda: app.window is not None and app.window.editor is not None)
    editor = app.window.editor
    assert editor.document.workflow.id == workflow_id
    position = editor.log_pane.selector.get_selected()
    assert editor.log_pane._entries[position] == older.run_id
    assert f"failed-{workflow_id}" in withdrawn
    assert f"running-{workflow_id}" not in withdrawn
    app.window.destroy()


def test_stop_run_without_a_window_stops_in_a_worker_and_releases(
    app: Any, wait_idle: Any
) -> None:
    from gi.repository import GLib

    calls: list[str] = []
    holds = [0]

    def stop(workflow_id: str) -> str:
        calls.append(workflow_id)
        return "stopped"

    hold, release = app.hold, app.release

    def counted_hold() -> None:
        holds[0] += 1
        hold()

    def counted_release() -> None:
        holds[0] -= 1
        release()

    app.bridge._stop = stop
    app.hold, app.release = counted_hold, counted_release
    workflow_id = str(uuid.uuid4())
    app.activate_action("stop-run", GLib.Variant("s", workflow_id))
    assert app.window is None
    assert holds[0] == 1
    assert wait_idle(lambda: holds[0] == 0)
    assert calls == [workflow_id]
    assert app.window is None


def test_the_running_notification_has_stop_and_show_run() -> None:
    from bazzite_scheduler.ui import notifications

    n = notifications.running("wf-1", "Backup", "run-9")
    assert n.id == "running-wf-1"
    assert [(b.label, b.action, b.target) for b in n.buttons] == [
        ("Stop", "app.stop-run", "wf-1"),
        ("Show Run", "app.show-run", "wf-1/run-9"),
    ]


def test_about_shows_the_dialog(app: Any, wait_idle: Any) -> None:
    app.activate_action("about", None)
    assert wait_idle(lambda: app.about_dialog is not None)
    assert app.about_dialog.get_developer_name() == "Dodo Tech Hub"
    app.window.destroy()


def test_stop_run_ignores_an_id_that_is_not_a_workflow_id(
    app: Any, wait_idle: Any
) -> None:
    from gi.repository import GLib

    calls: list[str] = []

    def stop(workflow_id: str) -> str:
        calls.append(workflow_id)
        return "stopped"

    app.bridge._stop = stop
    for bad in ("../../x", "wf-1", "", "A" * 36):
        app.activate_action("stop-run", GLib.Variant("s", bad))
    wait_idle()
    assert calls == []
    assert app.window is None
