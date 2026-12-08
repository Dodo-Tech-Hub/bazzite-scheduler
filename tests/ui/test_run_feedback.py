"""US1.4 to US1.6: running from the editor shows card states, the status line, the log, and a notification (FR-048 to FR-055)."""

import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def emit(text: str) -> Any:
    from bazzite_scheduler.engine.model import Action

    return Action(
        id=str(uuid.uuid4()), definition="test.emit-text", settings={"text": text}
    )


def make(store: Any, *actions: Any, name: str = "Run Feedback") -> str:
    from bazzite_scheduler.engine.model import Workflow

    workflow = Workflow(id=str(uuid.uuid4()), name=name, actions=tuple(actions))
    store.save(workflow)
    return workflow.id


def open_editor(window: Any, workflow_id: str, wait_idle: Any) -> Any:
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def card(editor: Any, index: int) -> Any:
    return editor.canvas.rows[editor.document.workflow.actions[index].id]


def finished(editor: Any) -> Callable[[], bool]:
    return lambda: editor.session.finished


def test_a_run_marks_cards_done_and_reports_the_time(
    window: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    editor = open_editor(
        window, make(store, emit("one"), emit("two\nthree")), wait_idle
    )
    started = time.monotonic()
    editor.activate_action("win.run", None)
    assert wait_idle(finished(editor))
    assert time.monotonic() - started < 2
    assert wait_idle(lambda: card(editor, 0).status_label.get_label() != "")
    assert card(editor, 0).status_label.get_label().startswith("Done in")
    assert card(editor, 1).status_label.get_label().startswith("Done in")
    assert find(editor, "status-text").get_label().startswith("Workflow completed in")
    results = card(editor, 1).results_box
    texts = []
    child = results.get_first_child()
    while child is not None:
        texts.append(child.get_label() if hasattr(child, "get_label") else "")
        child = child.get_next_sibling()
    assert any("Text" in t and "2" in t for t in texts), texts


def test_the_log_lists_every_action_and_copy_log_has_the_text(
    window: Any, store: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, make(store, emit("one"), emit("two")), wait_idle)
    editor.activate_action("win.run", None)
    assert wait_idle(finished(editor))
    rows = editor.log_pane.shown_rows()
    assert [r.message for r in rows if r.depth == 0] == ["Emit Text", "Emit Text"]
    assert all(r.duration_ms is not None for r in rows if r.depth == 0)
    assert editor.log_pane.roots.get_n_items() == 2
    assert editor.log_pane.shown_text().count("Emit Text") == 2
    assert window.copy_log_action.get_enabled()
    assert editor.log_pane.selector.get_selected() == 0


def test_a_failing_action_is_marked_with_the_message_and_later_cards_are_skipped(
    window: Any, put_fixture: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    workflow_id = put_fixture("failing.json")
    store.set_trust(workflow_id)  # imported workflows start untrusted
    editor = open_editor(window, workflow_id, wait_idle)
    editor.activate_action("win.run", None)
    assert wait_idle(finished(editor))
    assert wait_idle(lambda: card(editor, 1).error_label.get_visible())
    assert card(editor, 1).error_label.get_label()
    assert (
        find(editor, "status-text").get_label() == "Workflow failed: Run Test Command"
    )
    assert card(editor, 2).status_label.get_label() == "Skipped"


def test_a_timed_out_run_says_so(
    window: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    from bazzite_scheduler.engine import events
    from bazzite_scheduler.engine.model import Reason, RunResult, Trigger

    editor = open_editor(window, make(store, emit("x")), wait_idle)
    now = datetime.now(UTC)
    editor.session.begin()
    editor.session.apply(events.RunStarted("r", now, "w", "n", Trigger.EDITOR, 1))
    editor.session.apply(
        events.RunFinished(
            "r", now, RunResult.FAILED, Reason.TIMED_OUT, None, now, None
        )
    )
    assert find(editor, "status-text").get_label() == "Workflow failed: Timed out"


def test_a_refused_start_says_the_workflow_is_already_running(
    window: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    from bazzite_scheduler.engine import events
    from bazzite_scheduler.engine.model import Reason, RunResult

    editor = open_editor(window, make(store, emit("x")), wait_idle)
    now = datetime.now(UTC)
    editor.session.begin()
    editor.session.apply(
        events.RunFinished(
            "r", now, RunResult.SKIPPED, Reason.ALREADY_RUNNING, "busy", now, None
        )
    )
    assert find(editor, "status-text").get_label() == "This workflow is already running"


def test_the_canvas_is_read_only_during_a_run_and_stop_ends_it(
    window: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    editor = open_editor(
        window, make(store, emit("a"), emit("b"), emit("c")), wait_idle
    )
    editor.activate_action("win.step", None)  # runs one action, then pauses
    assert wait_idle(lambda: editor.session.state.value == "paused")
    assert editor.document.read_only
    assert find(editor, "status-text").get_label() == "Workflow paused"
    assert window.run_action.get_enabled() and window.stop_action.get_enabled()
    assert card(editor, 0).status_label.get_label().startswith("Done")
    editor.activate_action("win.stop", None)
    assert wait_idle(finished(editor))
    assert not editor.document.read_only
    assert find(editor, "status-text").get_label() == "Workflow stopped"


def test_run_resumes_a_paused_run(window: Any, store: Any, wait_idle: Any) -> None:
    editor = open_editor(window, make(store, emit("a"), emit("b")), wait_idle)
    editor.activate_action("win.step", None)
    assert wait_idle(lambda: editor.session.state.value == "paused")
    editor.activate_action("win.run", None)
    assert wait_idle(finished(editor))
    assert editor.session.result.value == "succeeded"


def test_run_is_blocked_by_a_missing_setting_and_shows_the_problem_card(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Action

    blank = Action(id=str(uuid.uuid4()), definition="files.copy", settings={})
    editor = open_editor(window, make(store, emit("a"), blank), wait_idle)
    editor.activate_action("win.run", None)
    wait_idle()
    assert editor.session.state.value == "idle"
    assert not editor.session.finished
    assert editor.model.selected == blank.id


def test_card_states_stay_until_the_next_edit(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.ui.model.document import RenameWorkflow

    editor = open_editor(window, make(store, emit("a")), wait_idle)
    editor.activate_action("win.run", None)
    assert wait_idle(finished(editor))
    wait_idle()
    assert card(editor, 0).status_label.get_label() != ""
    editor.document.apply(RenameWorkflow("Renamed"))
    assert wait_idle(lambda: card(editor, 0).status_label.get_label() == "")


def test_a_run_end_notification_is_sent_only_when_the_window_is_not_focused(
    app: Any, window: Any, store: Any, wait_idle: Any, monkeypatch: Any
) -> None:
    from bazzite_scheduler.ui import notifications

    sent: list[Any] = []
    monkeypatch.setattr(
        notifications, "send", lambda n, application=None: sent.append(n)
    )
    editor = open_editor(window, make(store, emit("a")), wait_idle)
    monkeypatch.setattr(window, "is_active", lambda: True)
    editor.activate_action("win.run", None)
    assert wait_idle(finished(editor))
    wait_idle()
    assert sent == []
    monkeypatch.setattr(window, "is_active", lambda: False)
    editor.activate_action("win.run", None)
    assert wait_idle(lambda: len(sent) == 1)
    assert sent[0].id.startswith("finished-")
    assert sent[0].buttons[0].action == "app.show-run"


def test_going_back_and_reopening_shows_the_same_run(
    window: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    workflow_id = make(store, emit("a"))
    editor = open_editor(window, workflow_id, wait_idle)
    editor.activate_action("win.run", None)
    assert wait_idle(finished(editor))
    window.go_back()
    assert wait_idle(lambda: window.editor is None)
    again = open_editor(window, workflow_id, wait_idle)
    assert find(again, "status-text").get_label().startswith("Workflow completed")


def test_bottom_pane_toggle_and_status_line_toggle_agree(
    window: Any, store: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, make(store, emit("a")), wait_idle)
    assert editor.bottom_pane_shown
    editor.activate_action("win.toggle-bottom-pane", None)
    assert not editor.bottom_pane_shown
    assert not editor.status.toggle.get_active()
    assert window.prefs.bottom_pane_shown is False


def test_the_header_has_run_step_and_stop_and_the_bottom_pane_has_a_log(
    window: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    editor = open_editor(window, make(store, emit("a")), wait_idle)
    for name, label in (("run", "Run"), ("step", "Step"), ("stop", "Stop")):
        button = find(editor, f"{name}-button")
        assert button.get_child().get_label() == label
    assert "suggested-action" in editor.run_button.get_css_classes()
    assert not window.stop_action.get_enabled()
    for name in ("multi-layout", "canvas-paned", "bottom-stack", "log", "run-selector"):
        assert find(editor, name) is not None, name
    assert find(editor, "status-line") is not None
    from gi.repository import Gtk

    assert (
        find(editor, "status-line").get_accessible_role() == Gtk.AccessibleRole.STATUS
    )
    assert find(editor, "status-text").get_label() == "Ready"


def test_a_run_that_cannot_start_ends_the_session_with_the_error(
    store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.actions import load_registry
    from bazzite_scheduler.ui.run_bridge import RunBridge

    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise ValueError("Disk full")

    bridge = RunBridge(load_registry(), store, store.runs, run=broken)
    assert bridge.start("w1")
    session = bridge.session("w1")
    assert wait_idle(lambda: session.finished)
    assert session.status_line().text == "Workflow failed: Disk full"
    assert bridge.start("w1")  # idle again
    assert wait_idle(lambda: session.finished)
