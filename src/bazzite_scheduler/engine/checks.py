"""Validation issues of a loaded workflow (FR-009). Issues block a run, loading never fails."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from bazzite_scheduler.engine.contract import ActionDefinition, FieldType, SettingField
from bazzite_scheduler.engine.model import Action, SettingValue, Workflow, is_uuid
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.variables import NAME_PATTERN


class IssueCode(StrEnum):
    UNKNOWN_ACTION = "unknown_action"
    ACTION_TOO_NEW = "action_too_new"
    MISSING_SETTING = "missing_setting"
    UNKNOWN_SETTING = "unknown_setting"
    BAD_SETTING_VALUE = "bad_setting_value"
    SHOW_WHEN_RUN_NOT_ALLOWED = "show_when_run_not_allowed"


@dataclass(frozen=True)
class Issue:
    code: IssueCode
    message: str
    action_index: int | None = None
    setting: str | None = None
    variable: str | None = None
    blocks_run: bool = True


def action_name(action: Action, definition: ActionDefinition | None) -> str:
    """The name shown for an action: its custom title, else the definition name."""
    if action.title:
        return action.title
    return definition.name if definition else action.definition


def action_label(
    index: int, action: Action, definition: ActionDefinition | None
) -> str:
    return f'Action {index + 1} "{action_name(action, definition)}"'


def _is_text_list(value: SettingValue) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _bad_value(field: SettingField, value: SettingValue) -> str | None:
    """A short reason when `value` does not fit the field, else None."""
    match field.type:
        case FieldType.TEXT_LIST | FieldType.PATH_LIST | FieldType.FILE_RULES:
            return None if _is_text_list(value) else "must be a list of text"
        case FieldType.NUMBER:
            return _bad_number(field, value)
        case FieldType.SWITCH:
            return None if isinstance(value, bool) else "must be on or off"
        case FieldType.CHOICE:
            allowed = {o.value for o in field.options}
            return (
                None
                if isinstance(value, str) and value in allowed
                else "is not one of the options"
            )
        case FieldType.VARIABLE:
            ok = isinstance(value, str) and (value == "" or NAME_PATTERN.match(value))
            return None if ok else "is not a valid variable name"
        case FieldType.WORKFLOW:
            ok = isinstance(value, str) and (value == "" or is_uuid(value))
            return None if ok else "is not a workflow id"
        case _:
            return None if isinstance(value, str) else "must be text"


def _bad_number(field: SettingField, value: SettingValue) -> str | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return "must be a number"
    if field.integer and not float(value).is_integer():
        return "must be a whole number"
    if field.minimum is not None and value < field.minimum:
        return f"must be at least {field.minimum:g}"
    if field.maximum is not None and value > field.maximum:
        return f"must be at most {field.maximum:g}"
    return None


def _is_empty(value: SettingValue) -> bool:
    return value == "" or value == []


def _setting_issues(
    index: int, action: Action, definition: ActionDefinition
) -> list[Issue]:
    label = action_label(index, action, definition)
    issues: list[Issue] = []
    fields = {f.key: f for f in definition.settings}
    for key in action.settings:
        if key not in fields:
            issues.append(
                Issue(
                    IssueCode.UNKNOWN_SETTING,
                    f'{label}: the setting "{key}" does not exist.',
                    index,
                    key,
                )
            )
    for key, field in fields.items():
        if key in action.settings:
            reason = _bad_value(field, action.settings[key])
            if reason:
                issues.append(
                    Issue(
                        IssueCode.BAD_SETTING_VALUE,
                        f'{label}: "{field.label}" {reason}.',
                        index,
                        key,
                    )
                )
                continue
        value = action.settings.get(key, field.default)
        if field.required and _is_empty(value):
            issues.append(
                Issue(
                    IssueCode.MISSING_SETTING,
                    f'{label}: "{field.label}" needs a value.',
                    index,
                    key,
                )
            )
    return issues


def check(workflow: Workflow, registry: Registry) -> list[Issue]:
    """Every issue of the workflow; a workflow with a blocking issue does not run."""
    issues: list[Issue] = []
    for index, action in enumerate(workflow.actions):
        definition = registry.get(action.definition)
        if definition is None:
            issues.append(
                Issue(
                    IssueCode.UNKNOWN_ACTION,
                    f"{action_label(index, action, None)}: this action is not available in this version.",
                    index,
                )
            )
            continue
        label = action_label(index, action, definition)
        if action.definition_version > definition.version:
            issues.append(
                Issue(
                    IssueCode.ACTION_TOO_NEW,
                    f"{label}: it was made by a newer version of Bazzite Scheduler.",
                    index,
                )
            )
            continue
        if action.show_when_run and not definition.can_show_when_run:
            issues.append(
                Issue(
                    IssueCode.SHOW_WHEN_RUN_NOT_ALLOWED,
                    f"{label}: it cannot be shown when run.",
                    index,
                )
            )
        issues.extend(_setting_issues(index, action, definition))
    return issues


def first_problem(issues: Sequence[Issue]) -> str:
    """The one-line summary used when a run is refused: first issue plus a count."""
    blocking = [i for i in issues if i.blocks_run]
    text = blocking[0].message
    if len(blocking) > 1:
        text += f" (and {len(blocking) - 1} more)"
    return text
