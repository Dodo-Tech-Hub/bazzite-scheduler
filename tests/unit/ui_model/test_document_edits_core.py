import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.contract import FieldType, SettingField
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.document import (
    AddAction,
    RenameWorkflow,
    SetSetting,
    WorkflowDocument,
)
from tests.unit.builders import emit_text, make_action, make_workflow
from tests.unit.fake_actions import make_definition


def test_add_action_fills_defaults_and_version() -> None:
    registry = load_registry()
    definition = registry.get("files.trash")
    assert definition is not None
    workflow = AddAction("files.trash", 0).apply(make_workflow(), registry)
    (action,) = workflow.actions
    assert action.definition == "files.trash"
    assert action.definition_version == definition.version
    assert dict(action.settings) == {f.key: f.default for f in definition.settings}
    assert action.settings["permanently"] is False
    assert not (action.disabled or action.ignore_input or action.show_when_run)


def test_add_action_includes_registry_auto_settings() -> None:
    registry = load_registry()
    definition = registry.get("dialogs.ask-text")
    assert definition is not None
    assert any(f.key == "if_nobody_can_answer" for f in definition.settings)
    workflow = AddAction("dialogs.ask-text", 0).apply(make_workflow(), registry)
    assert workflow.actions[0].settings["if_nobody_can_answer"] == "fail"


def test_add_action_uses_the_definition_version() -> None:
    definition = make_definition(
        "test.versioned",
        version=2,
        upgrades={1: lambda s: dict(s)},
        settings=(SettingField("n", "N", FieldType.NUMBER, 3),),
    )
    workflow = AddAction("test.versioned", 0).apply(
        make_workflow(), Registry([definition])
    )
    assert workflow.actions[0].definition_version == 2
    assert workflow.actions[0].settings["n"] == 3


def test_add_action_inserts_at_index_and_clamps() -> None:
    registry = load_registry()
    first, second = emit_text("1"), emit_text("2")
    base = make_workflow([first, second])
    middle = AddAction("test.emit-text", 1).apply(base, registry)
    assert [a.id for a in middle.actions][0::2] == [first.id, second.id]
    assert len(middle.actions) == 3
    assert AddAction("test.emit-text", 99).apply(base, registry).actions[2:] != ()
    assert (
        AddAction("test.emit-text", -4).apply(base, registry).actions[1].id == first.id
    )


def test_add_action_ids_are_unique_and_defaults_are_not_shared() -> None:
    registry = load_registry()
    edit_a = AddAction("files.get-specified", 0)
    edit_b = AddAction("files.get-specified", 0)
    assert edit_a.action_id != edit_b.action_id
    workflow = edit_b.apply(edit_a.apply(make_workflow(), registry), registry)
    first, second = workflow.actions
    assert first.settings["items"] is not second.settings["items"]


def test_add_unknown_definition_is_refused() -> None:
    with pytest.raises(ValueError, match=r"vendor\.nothing"):
        AddAction("vendor.nothing", 0).apply(make_workflow(), load_registry())


def test_add_action_has_no_merge_key() -> None:
    assert AddAction("test.emit-text", 0).merge_key is None


def test_set_setting_replaces_one_value() -> None:
    action = make_action("test.run-command", {"program": "a", "arguments": []})
    workflow = make_workflow([action])
    changed = SetSetting(action.id, "program", "echo").apply(workflow, load_registry())
    assert changed.actions[0].settings == {"program": "echo", "arguments": []}
    assert workflow.actions[0].settings["program"] == "a"


def test_set_setting_unknown_action_is_refused() -> None:
    with pytest.raises(ValueError, match="action"):
        SetSetting("nope", "k", "v").apply(make_workflow(), load_registry())


def test_set_setting_merge_key_only_for_text_like_fields() -> None:
    assert SetSetting("a1", "text", "x", text_like=True).merge_key == (
        "setting",
        "a1",
        "text",
    )
    assert SetSetting("a1", "flag", True).merge_key is None


def test_rename_workflow_trims_and_has_a_merge_key() -> None:
    edit = RenameWorkflow("  My Flow  ")
    assert edit.merge_key == ("name",)
    assert edit.apply(make_workflow(), load_registry()).name == "My Flow"


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_blank_name_becomes_untitled(blank: str) -> None:
    result = RenameWorkflow(blank).apply(make_workflow(), load_registry())
    assert result.name == "Untitled Workflow"


def test_long_name_is_cut_to_100() -> None:
    result = RenameWorkflow("x" * 150).apply(make_workflow(), load_registry())
    assert result.name == "x" * 100


def test_edits_run_through_a_document_with_undo() -> None:
    document = WorkflowDocument(make_workflow(name="Old"), load_registry())
    document.apply(AddAction("test.emit-text", 0))
    action_id = document.workflow.actions[0].id
    for text in ("h", "he", "hel"):
        document.apply(SetSetting(action_id, "text", text, text_like=True))
    document.apply(RenameWorkflow("New"))
    assert len(document.past) == 3  # add, the typed text as one step, the rename
    document.undo()
    document.undo()
    assert document.workflow.actions[0].settings["text"] == ""
