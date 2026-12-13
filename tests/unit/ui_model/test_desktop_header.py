from pathlib import Path

from bazzite_scheduler.engine.model import TriggerSettings, WorkflowType
from bazzite_scheduler.triggers.desktop_entries import Entry, Place
from bazzite_scheduler.ui.model.desktop_header import header_for
from tests.unit.builders import make_workflow


def test_quick_action_explains_file_manager_limits_and_actual_menu_name() -> None:
    workflow = make_workflow(
        type=WorkflowType.QUICK_ACTION,
        name="Resize Pictures",
        trigger=TriggerSettings(
            desktop={
                "kind": "images",
                "file_managers": "files",
                "icon": "",
                "show_progress_window": False,
            }
        ),
    )
    menu = Entry(
        Place.FILES, workflow.id, Path("/unused"), 0o700, "", "Resize Pictures (2)"
    )
    header = header_for(workflow, [menu])
    assert header is not None
    assert header.sentence == "Workflow receives image files in Files"
    assert header.names == ("Resize Pictures (2)",)
    assert "nothing" not in header.kinds
    assert any("checked when" in note for note in header.notes)
    assert any("no icons" in note for note in header.notes)
    assert any("selected text" in note for note in header.notes)


def test_application_offers_nothing_and_uses_the_launcher_name() -> None:
    workflow = make_workflow(type=WorkflowType.APPLICATION, name="Open workflow")
    header = header_for(workflow)
    assert header is not None
    assert (
        header.sentence
        == "Application receives nothing opened with it or dropped on it"
    )
    assert "nothing" in header.kinds
    assert header.names == ("Open workflow",)


def test_blank_quick_action_name_has_an_in_place_message() -> None:
    header = header_for(make_workflow(type=WorkflowType.QUICK_ACTION, name=" "))
    assert header is not None
    assert "Give this workflow a name." in header.notes


def test_entry_errors_are_filtered_by_workflow_and_place() -> None:
    from bazzite_scheduler.triggers import SyncProblem
    from bazzite_scheduler.ui.model.desktop_header import problem_lines

    workflow_id = make_workflow().id
    problems = [
        SyncProblem(workflow_id, Place.DOLPHIN, "The disk is full."),
        SyncProblem(None, Place.FILES, "The desktop folder is not writable."),
        SyncProblem(workflow_id, "Timer", "An unrelated unit failed."),
        SyncProblem(make_workflow().id, Place.LAUNCHER, "A name is already in use."),
    ]
    assert problem_lines(workflow_id, problems) == (
        "Not added to Dolphin: The disk is full.",
        "Not added to Files: The desktop folder is not writable.",
    )


def test_untrusted_desktop_workflow_explains_when_entries_appear() -> None:
    from bazzite_scheduler.engine.model import Trust

    workflow = make_workflow(type=WorkflowType.QUICK_ACTION, trust=Trust.UNTRUSTED)
    header = header_for(workflow)
    assert header is not None
    assert "Desktop entries are created after you review this workflow." in header.notes
