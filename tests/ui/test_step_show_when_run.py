"""US7: Step, Run and Stop while paused, and the Show when run dialog (FR-052, FR-053).

Secret settings reach the dialog as `[hidden]`; they must never be shown or sent back.
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


@pytest.fixture(autouse=True)
def desktop(monkeypatch: pytest.MonkeyPatch) -> None:
    """The runner shows Show when run only where a window can open; Broadway sets neither variable."""
    monkeypatch.setenv("DISPLAY", ":99")


def open_editor(window: Any, put_fixture: Any, wait_idle: Any, store: Any) -> Any:
    workflow_id = put_fixture("three-step.json")
    store.set_trust(workflow_id)  # an import is untrusted until reviewed
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def state(editor: Any) -> Any:
    return editor.session.state


def wait_state(editor: Any, wait_idle: Any, name: str) -> None:
    assert wait_idle(lambda: state(editor).value == name), (
        state(editor),
        editor.session.result,
        editor.session.message,
        editor.session.reason,
    )


def card_status(editor: Any, index: int) -> Any:
    return editor.model.cards[index].status


def test_step_runs_one_action_per_press_and_marks_the_next_card(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any, find: Any
) -> None:
    from bazzite_scheduler.ui.model.canvas import CardStatus

    editor = open_editor(window, put_fixture, wait_idle, store)
    editor.activate_action("win.step", None)
    wait_state(editor, wait_idle, "paused")
    assert find(editor, "status-text").get_label() == "Workflow paused"
    assert editor.session.next_index == 1
    assert card_status(editor, 0) is CardStatus.DONE
    assert card_status(editor, 1) is CardStatus.NEXT
    editor.activate_action("win.step", None)
    assert wait_idle(lambda: editor.session.next_index == 2)
    assert card_status(editor, 1) is CardStatus.DONE
    assert card_status(editor, 2) is CardStatus.NEXT
    assert wait_idle(
        lambda: (
            editor.canvas.rows[editor.model.cards[2].action_id].status_label.get_label()
            == "Next"
        )
    )


def test_run_resumes_a_paused_run_to_the_end(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    editor.activate_action("win.step", None)
    wait_state(editor, wait_idle, "paused")
    editor.activate_action("win.run", None)
    assert wait_idle(lambda: editor.session.finished)
    assert editor.session.result.value == "succeeded"
    assert all(
        editor.session.per_action[i].outcome.value == "succeeded" for i in range(3)
    )


def test_stop_while_paused_ends_the_run_as_stopped(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    editor.activate_action("win.step", None)
    wait_state(editor, wait_idle, "paused")
    editor.activate_action("win.stop", None)
    assert wait_idle(lambda: editor.session.finished)
    assert editor.session.result.value == "stopped"


def set_show_when_run(editor: Any, index: int = 0, value: bool = True) -> str:
    from bazzite_scheduler.ui.model.document import SetSwitch

    action_id = editor.document.workflow.actions[index].id
    assert editor.document.apply(SetSwitch(action_id, "show_when_run", value))
    return str(action_id)


def run_until_question(editor: Any, wait_idle: Any) -> Any:
    editor.activate_action("win.run", None)
    assert wait_idle(lambda: editor.question_dialog is not None), state(editor)
    return editor.question_dialog


def test_the_dialog_shows_the_card_settings_and_continue_uses_the_edit_once(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    set_show_when_run(editor)
    dialog = run_until_question(editor, wait_idle)
    assert dialog.get_title() == "Emit Text"
    assert dialog.get_name() == "show-when-run"
    assert state(editor).value == "waiting_for_answer"
    assert dialog.values == {"text": "first"}
    dialog.rows["text"].view.get_buffer().set_text("edited")
    dialog.continue_button.emit("clicked")
    assert wait_idle(lambda: editor.session.finished)
    assert editor.session.per_action[0].results.first_values == ("edited",)
    assert editor.question_dialog is None
    # For this run only: the saved workflow keeps its value.
    workflow = store.load(editor.document.workflow.id)
    assert workflow.actions[0].settings["text"] == "first"
    assert editor.document.workflow.actions[0].settings["text"] == "first"


def test_cancel_ends_the_run_as_stopped(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    set_show_when_run(editor)
    dialog = run_until_question(editor, wait_idle)
    dialog.cancel_button.emit("clicked")
    assert wait_idle(lambda: editor.session.finished)
    assert editor.session.result.value == "stopped"
    assert 0 not in editor.session.per_action  # the action never ran
    assert editor.question_dialog is None


def test_closing_the_dialog_any_other_way_is_cancel(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    set_show_when_run(editor)
    dialog = run_until_question(editor, wait_idle)
    dialog.force_close()
    assert wait_idle(lambda: editor.session.finished)
    assert editor.session.result.value == "stopped"


def test_run_finished_closes_an_open_dialog(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    set_show_when_run(editor)
    dialog = run_until_question(editor, wait_idle)
    editor.activate_action("win.stop", None)
    assert wait_idle(lambda: editor.session.finished)
    assert editor.question_dialog is None
    assert dialog._closed or wait_idle(lambda: dialog._closed)


def test_the_switch_is_hidden_for_actions_that_do_not_allow_it(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    emit = editor.canvas.rows[editor.document.workflow.actions[0].id]
    assert emit.show_when_run.get_visible()
    assert editor.add_action("dialogs.confirm")
    wait_idle()
    asking = editor.canvas.rows[editor.document.workflow.actions[-1].id]
    assert not asking.show_when_run.get_visible()


def secret_event(shown: str = "[hidden]") -> Any:
    from bazzite_scheduler.engine import events
    from bazzite_scheduler.engine.contract import FieldType, SettingField

    fields = (
        SettingField(key="user", label="User", type=FieldType.TEXT, default=""),
        SettingField(
            key="token", label="Token", type=FieldType.TEXT, default="", secret=True
        ),
    )
    return events.ShowWhenRun(
        "r1", datetime.now(UTC), 0, {"user": "me", "token": shown}, fields
    )


def make_dialog(wait_idle: Any, answers: list[Any], event: Any | None = None) -> Any:
    from bazzite_scheduler.ui.run_dialogs import ShowWhenRunDialog

    return ShowWhenRunDialog(
        "Login", event or secret_event(), lambda: [], lambda: [], answers.append
    )


def test_a_secret_row_never_shows_hidden_and_an_untouched_one_is_not_sent(
    window: Any, wait_idle: Any
) -> None:
    answers: list[Any] = []
    dialog = make_dialog(wait_idle, answers)
    assert dialog.values["token"] == ""
    assert "[hidden]" not in repr(dialog.values)
    assert dialog.rows["token"].row.get_text() == ""
    dialog.rows["user"].row.set_text("you")
    dialog.continue_run()
    assert answers == [{"user": "you"}]


def test_a_secret_the_person_typed_is_sent_and_hidden_never_is(
    window: Any, wait_idle: Any
) -> None:
    answers: list[Any] = []
    dialog = make_dialog(wait_idle, answers)
    dialog.rows["token"].row.set_text("[hidden]")
    assert dialog.edits() == {}
    dialog.rows["token"].row.set_text("s3cret")
    assert dialog.edits() == {"token": "s3cret"}
    dialog.continue_run()
    assert answers == [{"token": "s3cret"}]


def test_the_bridge_drops_hidden_and_answers_through_the_run_control(
    window: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.runner import RunControl
    from bazzite_scheduler.ui.model.run_session import UiRunState

    bridge = window.bridge
    control = RunControl()
    bridge._controls["w1"] = control
    bridge.session("w1").state = UiRunState.WAITING_FOR_ANSWER
    bridge.answer_show_when_run("w1", {"token": "[hidden]", "user": "you"})
    assert control.answer is not None
    assert control.answer.settings == {"user": "you"}
    assert bridge.session("w1").state.value == "running"
    bridge.answer_show_when_run("w1", None)
    assert control.answer.settings is None
    assert bridge.session("w1").state is UiRunState.STOPPING


def test_a_question_that_arrives_while_the_editor_is_closed_is_shown_on_reopen(
    window: Any, put_fixture: Any, wait_idle: Any, store: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, store)
    workflow_id = editor.document.workflow.id
    set_show_when_run(editor, 1)
    editor.activate_action("win.step", None)
    wait_state(editor, wait_idle, "paused")
    session = window.bridge.session(workflow_id)
    window.go_back()
    assert wait_idle(lambda: window.editor is None)
    # The run goes on with no editor page: the question arrives with nobody to show it.
    window.bridge._controls[workflow_id].resume()
    assert wait_idle(lambda: session.state.value == "waiting_for_answer")
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    assert wait_idle(lambda: window.editor.question_dialog is not None)
