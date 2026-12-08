from dataclasses import replace

import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.contract import FieldType, Option, SettingField
from bazzite_scheduler.engine.model import Action
from bazzite_scheduler.ui.model.settings_form import (
    ControlKind,
    RuleParts,
    control_for,
    has_insert_variable,
    join_rule,
    rule_problem,
    split_rule,
    visible_fields,
    with_property,
)
from tests.unit.builders import make_action
from tests.unit.fake_actions import make_definition


def field(type: FieldType, default: object = "", **extra: object) -> SettingField:
    return SettingField("k", "K", type, default, **extra)  # type: ignore[arg-type]


def options(count: int) -> tuple[Option, ...]:
    return tuple(Option(f"o{i}", f"O{i}") for i in range(count))


@pytest.mark.parametrize(
    ("type", "kind"),
    [
        (FieldType.TEXT, ControlKind.ENTRY),
        (FieldType.MULTILINE_TEXT, ControlKind.MULTILINE),
        (FieldType.TEXT_LIST, ControlKind.TEXT_LIST),
        (FieldType.SCRIPT, ControlKind.SCRIPT),
        (FieldType.COMMAND, ControlKind.COMMAND),
        (FieldType.NUMBER, ControlKind.NUMBER),
        (FieldType.SWITCH, ControlKind.SWITCH),
        (FieldType.FILE, ControlKind.FILE),
        (FieldType.FOLDER, ControlKind.FOLDER),
        (FieldType.PATH_LIST, ControlKind.PATH_LIST),
        (FieldType.VARIABLE, ControlKind.VARIABLE_COMBO),
        (FieldType.APP, ControlKind.APP_PICKER),
        (FieldType.WORKFLOW, ControlKind.WORKFLOW_COMBO),
        (FieldType.FILE_RULES, ControlKind.FILE_RULES),
    ],
)
def test_control_for_every_field_type(type: FieldType, kind: ControlKind) -> None:
    assert control_for(field(type)) is kind


def test_every_field_type_has_a_control() -> None:
    for type in FieldType:
        control_for(field(type, options=options(2) if type is FieldType.CHOICE else ()))


def test_choice_is_toggle_group_up_to_five_then_combo() -> None:
    assert (
        control_for(field(FieldType.CHOICE, options=options(2)))
        is ControlKind.TOGGLE_GROUP
    )
    assert (
        control_for(field(FieldType.CHOICE, options=options(5)))
        is ControlKind.TOGGLE_GROUP
    )
    assert control_for(field(FieldType.CHOICE, options=options(6))) is ControlKind.COMBO


def test_secret_text_is_a_password_entry() -> None:
    assert control_for(field(FieldType.TEXT, secret=True)) is ControlKind.PASSWORD_ENTRY


def test_file_rules_has_its_own_control_not_text_list() -> None:
    assert control_for(field(FieldType.FILE_RULES, [])) is ControlKind.FILE_RULES


def test_insert_variable_for_substituted_fields_never_script() -> None:
    yes = {
        FieldType.TEXT,
        FieldType.MULTILINE_TEXT,
        FieldType.TEXT_LIST,
        FieldType.COMMAND,
        FieldType.FILE,
        FieldType.FOLDER,
        FieldType.PATH_LIST,
    }
    for type in FieldType:
        expected = type in yes
        extra = {"options": options(2)} if type is FieldType.CHOICE else {}
        assert has_insert_variable(field(type, **extra)) is expected
    assert not has_insert_variable(field(FieldType.SCRIPT))


def keys(fields: tuple[SettingField, ...]) -> list[str]:
    return [f.key for f in fields]


def test_if_nobody_can_answer_hidden_unless_a_person_is_asked() -> None:
    registry = load_registry()
    ask = registry.get("dialogs.ask-text")
    assert ask is not None and ask.needs_person
    assert "if_nobody_can_answer" in keys(visible_fields(ask, make_action(ask.id)))
    # An action that can show when run: hidden until the switch is on.
    other = next(
        d
        for d in registry.all()
        if d.can_show_when_run and not d.needs_person and d.needs_person_when is None
    )
    action = make_action(other.id)
    assert "if_nobody_can_answer" not in keys(visible_fields(other, action))
    shown = replace(action, show_when_run=True)
    assert "if_nobody_can_answer" in keys(visible_fields(other, shown))


def test_needs_person_when_shows_the_setting() -> None:
    definition = make_definition(
        "test.when",
        settings=(
            SettingField("mode", "Mode", FieldType.CHOICE, "o0", options=options(2)),
        ),
        needs_person_when=("mode", "o1"),
        can_show_when_run=False,
    )
    from bazzite_scheduler.engine.registry import Registry

    stored = Registry([definition]).get("test.when")  # adds if_nobody_can_answer
    assert stored is not None
    definition = stored
    off = Action("a" * 8, "test.when", {"mode": "o0"})
    on = Action("a" * 8, "test.when", {"mode": "o1"})
    assert "if_nobody_can_answer" not in keys(visible_fields(definition, off))
    assert "if_nobody_can_answer" in keys(visible_fields(definition, on))


def test_shown_when_follows_the_controller() -> None:
    definition = make_definition(
        "test.shown",
        settings=(
            SettingField("flag", "Flag", FieldType.SWITCH, False),
            SettingField("more", "More", FieldType.TEXT, "", shown_when=("flag", True)),
        ),
    )
    off = make_action("test.shown", {"flag": False})
    on = make_action("test.shown", {"flag": True})
    assert keys(visible_fields(definition, off)) == ["flag"]
    assert keys(visible_fields(definition, on)) == ["flag", "more"]
    assert keys(visible_fields(definition, make_action("test.shown"))) == ["flag"]


def test_rule_split_and_join_round_trip() -> None:
    for text in (
        "name contains report",
        "size more_than 10 MB",
        "kind is image",
        "name is ",
    ):
        assert join_rule(split_rule(text)) == text
    assert split_rule("size more_than 10 MB") == RuleParts("size", "more_than", "10 MB")
    assert split_rule("") == RuleParts("name", "contains", "")


def test_changing_the_property_fixes_the_test_and_value() -> None:
    parts = with_property(RuleParts("name", "contains", "x"), "size")
    assert parts.prop == "size" and parts.test == "more_than"
    assert with_property(parts, "kind").value == "folder"
    assert with_property(RuleParts("name", "ends_with", "x"), "extension").test == "is"


def test_rule_problem_uses_the_filter_files_parser() -> None:
    assert rule_problem("name contains report") is None
    assert rule_problem("size more_than 10 MB") is None
    assert rule_problem("size more_than lots") is not None
    assert rule_problem("kind is banana") is not None
