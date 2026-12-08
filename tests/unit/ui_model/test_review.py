"""ReviewView groups what a workflow touches, per action in run order (FR-058, FR-060)."""

from bazzite_scheduler import triggers
from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.contract import FieldType, SettingField, Touch, TouchKind
from bazzite_scheduler.engine.model import Trust, Workflow
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.document import (
    AddAction,
    DuplicateAction,
    MoveAction,
    RemoveAction,
    RenameAction,
    RenameWorkflow,
    SetSetting,
    SetSwitch,
    WorkflowDocument,
)
from bazzite_scheduler.ui.model.review import build_review
from tests.unit.builders import emit_text, make_action, make_workflow
from tests.unit.fake_actions import make_definition

SCRIPT = "echo one\nrm -rf /tmp/nothing-here\n"


def untrusted_workflow() -> Workflow:
    return make_workflow(
        [
            make_action("files.get-specified", {"items": ["/tmp/a", "/tmp/b"]}),
            make_action(
                "utilities.shell-script",
                {"shell": "bash", "script": SCRIPT, "run_on": "host"},
            ),
            make_action("files.trash", {"permanently": True}),
            make_action("files.trash", {"permanently": False}, disabled=True),
            make_action("dialogs.ask-text", {}),
            emit_text("note", show_when_run=True),
        ],
        trust=Trust.UNTRUSTED,
    )


def test_groups_follow_run_order_and_list_disabled_actions_as_disabled() -> None:
    view = build_review(untrusted_workflow(), load_registry(), triggers.TYPE_RULES)
    assert [g.number for g in view.groups] == [1, 2, 3, 4, 5, 6]
    assert [g.disabled for g in view.groups] == [
        False,
        False,
        False,
        True,
        False,
        False,
    ]
    assert view.groups[3].accessible_name == "Step 4: Move to Trash (disabled)"
    assert [g.accessible_name for g in view.groups][:3] == [
        "Step 1: Get Specified Files",
        "Step 2: Run Shell Script",
        "Step 3: Move to Trash",
    ]


def test_a_custom_title_names_the_group() -> None:
    workflow = make_workflow([make_action("files.trash", title="Clean up")])
    (group,) = build_review(workflow, load_registry()).groups
    assert group.title == "Clean up"
    assert group.accessible_name == "Step 1: Clean up"


def test_script_text_is_shown_in_full_and_the_host_is_called_out() -> None:
    view = build_review(untrusted_workflow(), load_registry())
    shell = view.groups[1]
    assert shell.runs_on_host
    assert "Runs on the host" in shell.callouts
    script = next(t for t in shell.touches if t.label == "Script")
    assert script.value == SCRIPT
    assert script.monospace
    assert script.callout == "Runs on the host"
    assert not view.groups[0].runs_on_host


def test_paths_and_permanent_deletion_are_called_out() -> None:
    view = build_review(untrusted_workflow(), load_registry())
    paths = next(t for t in view.groups[0].touches if t.label == "Items")
    assert paths.value == "/tmp/a, /tmp/b"
    trash = view.groups[2]
    assert "Deletes permanently" in trash.callouts
    assert any(
        t.operation == "Deletes permanently" and t.callout == "Deletes permanently"
        for t in trash.touches
    )
    assert view.has_callouts


def test_moving_to_the_trash_is_not_a_callout() -> None:
    workflow = make_workflow([make_action("files.trash", {"permanently": False})])
    (group,) = build_review(workflow, load_registry()).groups
    assert group.callouts == ()
    assert [t.operation for t in group.touches] == ["Moves to Trash"]


def test_asks_a_person_flag_and_the_trigger_line() -> None:
    view = build_review(untrusted_workflow(), load_registry(), triggers.TYPE_RULES)
    assert [g.needs_person for g in view.groups] == [
        False,
        False,
        False,
        False,
        True,
        True,
    ]
    assert view.trigger_line == "Runs when you press Run or from the command line."


def test_secret_values_stay_hidden() -> None:
    definition = make_definition(
        "test.secret",
        settings=(
            SettingField(
                "token",
                "Token",
                FieldType.TEXT,
                "",
                secret=True,
                touch=Touch(TouchKind.ADDRESS),
            ),
        ),
    )
    workflow = make_workflow([make_action("test.secret", {"token": "hunter2"})])
    view = build_review(workflow, Registry([definition]))
    assert "hunter2" not in repr(view)
    assert view.groups[0].touches[0].value == "[hidden]"


def test_no_applied_edit_changes_trust() -> None:
    registry = load_registry()
    first = emit_text("a")
    document = WorkflowDocument(make_workflow([first], trust=Trust.UNTRUSTED), registry)
    add = AddAction("test.emit-text", 1)
    for edit in (
        add,
        SetSetting(first.id, "text", "b"),
        SetSwitch(first.id, "disabled", True),
        RenameAction(first.id, "T"),
        DuplicateAction(first.id),
        MoveAction(first.id, 1),
        RemoveAction(add.action_id),
        RenameWorkflow("Other"),
    ):
        document.apply(edit)
        assert document.workflow.trust is Trust.UNTRUSTED
    while document.can_undo:
        document.undo()
        assert document.workflow.trust is Trust.UNTRUSTED
    while document.can_redo:
        document.redo()
        assert document.workflow.trust is Trust.UNTRUSTED


def test_hidden_and_direction_changing_characters_are_spelled_out_and_called_out() -> (
    None
):
    from bazzite_scheduler.ui.model.review import HIDDEN_CHARACTERS, reveal

    assert reveal("plain\ttext\nline") == ("plain\ttext\nline", False)
    assert reveal("a‮b​c﻿\x07") == (
        "a⟨U+202E⟩b⟨U+200B⟩c⟨U+FEFF⟩⟨U+0007⟩",
        True,
    )
    workflow = make_workflow(
        [
            make_action(
                "utilities.shell-script",
                {"shell": "bash", "script": "echo ok‮ # evil", "run_on": "host"},
            )
        ],
        trust=Trust.UNTRUSTED,
    )
    group = build_review(workflow, load_registry(), triggers.TYPE_RULES).groups[0]
    script = next(t for t in group.touches if "⟨U+202E⟩" in t.value)
    assert "‮" not in script.value
    assert script.hidden_callout == HIDDEN_CHARACTERS
    assert HIDDEN_CHARACTERS in group.callouts


def test_a_card_title_with_a_direction_mark_is_spelled_out() -> None:
    from bazzite_scheduler.ui.model.review import HIDDEN_CHARACTERS

    action = make_action("test.emit-text", {"text": "x"})
    from dataclasses import replace

    workflow = make_workflow([replace(action, title="Mov‮ed")], trust=Trust.UNTRUSTED)
    group = build_review(workflow, load_registry(), triggers.TYPE_RULES).groups[0]
    assert group.title == "Mov⟨U+202E⟩ed"
    assert HIDDEN_CHARACTERS in group.callouts


def test_text_without_hidden_characters_has_no_hidden_callout() -> None:
    group = build_review(
        untrusted_workflow(), load_registry(), triggers.TYPE_RULES
    ).groups[1]
    assert all(t.hidden_callout is None for t in group.touches)
