"""Which control a setting gets and which settings show (data-model: SettingsForm)."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

# ponytail: the rule helpers read the Filter Files vocabulary from actions, a deliberate exception to "ui.model imports no actions" (analysis A8); move TESTS to the engine if a second action needs rules.
from bazzite_scheduler.actions.file_rules import KINDS, TESTS, RuleError, parse
from bazzite_scheduler.engine.contract import ActionDefinition, FieldType, SettingField
from bazzite_scheduler.engine.model import Action, SettingValue
from bazzite_scheduler.engine.registry import IF_NOBODY_CAN_ANSWER


class ControlKind(StrEnum):
    ENTRY = "entry"
    PASSWORD_ENTRY = "password_entry"  # noqa: S105
    MULTILINE = "multiline"
    SCRIPT = "script"
    COMMAND = "command"
    NUMBER = "number"
    SWITCH = "switch"
    TOGGLE_GROUP = "toggle_group"
    COMBO = "combo"
    FILE = "file"
    FOLDER = "folder"
    PATH_LIST = "path_list"
    TEXT_LIST = "text_list"
    VARIABLE_COMBO = "variable_combo"
    APP_PICKER = "app_picker"
    WORKFLOW_COMBO = "workflow_combo"
    FILE_RULES = "file_rules"


MAX_TOGGLES = 5

_SIMPLE = {
    FieldType.MULTILINE_TEXT: ControlKind.MULTILINE,
    FieldType.SCRIPT: ControlKind.SCRIPT,
    FieldType.COMMAND: ControlKind.COMMAND,
    FieldType.NUMBER: ControlKind.NUMBER,
    FieldType.SWITCH: ControlKind.SWITCH,
    FieldType.FILE: ControlKind.FILE,
    FieldType.FOLDER: ControlKind.FOLDER,
    FieldType.PATH_LIST: ControlKind.PATH_LIST,
    FieldType.TEXT_LIST: ControlKind.TEXT_LIST,
    FieldType.VARIABLE: ControlKind.VARIABLE_COMBO,
    FieldType.APP: ControlKind.APP_PICKER,
    FieldType.WORKFLOW: ControlKind.WORKFLOW_COMBO,
    FieldType.FILE_RULES: ControlKind.FILE_RULES,
}

INSERT_VARIABLE_TYPES = frozenset(
    {
        FieldType.TEXT,
        FieldType.MULTILINE_TEXT,
        FieldType.TEXT_LIST,
        FieldType.COMMAND,
        FieldType.FILE,
        FieldType.FOLDER,
        FieldType.PATH_LIST,
    }
)


def control_for(field: SettingField) -> ControlKind:
    """The control for a field: 2 to 5 choices are a toggle group, more are a combo box."""
    if field.type is FieldType.TEXT:
        return ControlKind.PASSWORD_ENTRY if field.secret else ControlKind.ENTRY
    if field.type is FieldType.CHOICE:
        many = len(field.options) > MAX_TOGGLES
        return ControlKind.COMBO if many else ControlKind.TOGGLE_GROUP
    return _SIMPLE[field.type]


def has_insert_variable(field: SettingField) -> bool:
    """Substituted fields offer Insert Variable; a script never does (it reads the environment)."""
    return field.type in INSERT_VARIABLE_TYPES


def _needs_person(
    definition: ActionDefinition, effective: Mapping[str, SettingValue]
) -> bool:
    if definition.needs_person:
        return True
    when = definition.needs_person_when
    return when is not None and effective.get(when[0]) == when[1]


def visible_fields(
    definition: ActionDefinition, action: Action
) -> tuple[SettingField, ...]:
    """The fields to show: `if_nobody_can_answer` only when someone is asked, `shown_when` honored."""
    effective = {f.key: f.default for f in definition.settings} | dict(action.settings)
    asks = action.show_when_run or _needs_person(definition, effective)
    shown: list[SettingField] = []
    for field in definition.settings:
        if field.key == IF_NOBODY_CAN_ANSWER and not asks:
            continue
        if field.shown_when is not None:
            controller, expected = field.shown_when
            if effective.get(controller) != expected:
                continue
        shown.append(field)
    return tuple(shown)


@dataclass(frozen=True)
class RuleParts:
    """One Filter Files rule as three parts: property, test, value."""

    prop: str
    test: str
    value: str


PROPERTIES = tuple(TESTS)
RULE_KINDS = KINDS


def split_rule(text: str) -> RuleParts:
    """Cut a rule string into its parts; an unfinished string gives the first property and test."""
    parts = text.split(" ", 2)
    if len(parts) == 3 and parts[0] in TESTS:
        return RuleParts(*parts)
    prop = PROPERTIES[0]
    return RuleParts(prop, TESTS[prop][0], "")


def join_rule(parts: RuleParts) -> str:
    return f"{parts.prop} {parts.test} {parts.value}"


def with_property(parts: RuleParts, prop: str) -> RuleParts:
    """Change the property; the test resets when it does not fit, and a kind value resets too."""
    test = parts.test if parts.test in TESTS[prop] else TESTS[prop][0]
    value = (
        RULE_KINDS[0] if prop == "kind" else ("" if prop != parts.prop else parts.value)
    )
    return RuleParts(prop, test, value)


def rule_problem(text: str) -> str | None:
    """Why a rule does not work, in the words of Filter Files, or None."""
    try:
        parse(text)
    except RuleError as error:
        return str(error)
    return None
