"""Validation issues of a loaded workflow (FR-009). Issues block a run, loading never fails."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from bazzite_scheduler.engine import kinds, variables
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    CheckInput,
    FieldType,
    SettingField,
)
from bazzite_scheduler.engine.model import (
    Action,
    Kind,
    SettingValue,
    Workflow,
    WorkflowType,
    is_uuid,
)
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.variables import BUILTINS, NAME_PATTERN

if TYPE_CHECKING:
    from bazzite_scheduler.engine.hooks import TypeRules


class IssueCode(StrEnum):
    MISSING_SCHEDULE = "missing_schedule"
    BAD_SCHEDULE = "bad_schedule"
    MISSING_FOLDER = "missing_folder"
    BAD_FOLDER = "bad_folder"
    MISSING_EVENT = "missing_event"
    BAD_EVENT = "bad_event"
    BAD_CONDITIONS = "bad_conditions"
    NO_WORKING_EVENT = "no_working_event"
    UNKNOWN_ACTION = "unknown_action"
    ACTION_TOO_NEW = "action_too_new"
    MISSING_SETTING = "missing_setting"
    UNKNOWN_SETTING = "unknown_setting"
    BAD_SETTING_VALUE = "bad_setting_value"
    SHOW_WHEN_RUN_NOT_ALLOWED = "show_when_run_not_allowed"
    KIND_MISMATCH = "kind_mismatch"
    UNKNOWN_VARIABLE = "unknown_variable"
    BAD_VARIABLE_NAME = "bad_variable_name"
    DUPLICATE_VARIABLE = "duplicate_variable"
    ACTION_PROBLEM = "action_problem"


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
    effective = {k: f.default for k, f in fields.items()} | dict(action.settings)
    for key, field in fields.items():
        if field.shown_when is not None:
            controller, expected = field.shown_when
            if effective.get(controller) != expected:
                continue  # hidden: neither required nor checked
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


class JunctionState(StrEnum):
    MATCH = "match"
    CONVERTED = "converted"
    MISMATCH = "mismatch"
    IGNORED = "ignored"
    NO_INPUT = "no_input"
    NONE = "none"


@dataclass(frozen=True)
class Junction:
    """What the input of one action looks like: its provider, the kinds, and a state."""

    action_index: int
    provider_index: int | None
    state: JunctionState
    provided: Kind | None
    accepts: frozenset[Kind]


def junctions(workflow: Workflow, registry: Registry) -> list[Junction]:
    """One junction per action, comparing it with the nearest enabled provider above."""
    result: list[Junction] = []
    provider: int | None = None
    provided: Kind | None = None
    for index, action in enumerate(workflow.actions):
        definition = registry.get(action.definition)
        if definition is None or action.disabled:
            result.append(
                Junction(index, provider, JunctionState.NONE, provided, frozenset())
            )
            continue
        accepts = definition.accepts
        if action.ignore_input:
            state = JunctionState.IGNORED
        elif not accepts:
            state = JunctionState.NONE
        elif provider is None or provided is None:
            state = (
                JunctionState.NONE
                if definition.input_optional
                else JunctionState.NO_INPUT
            )
        else:
            step = kinds.resolve(provided, accepts).step
            state = {
                kinds.Step.PASS: JunctionState.MATCH,
                kinds.Step.RELABEL: JunctionState.MATCH,
                kinds.Step.CONVERT: JunctionState.CONVERTED,
                kinds.Step.MISMATCH: JunctionState.MISMATCH,
            }[step]
        result.append(Junction(index, provider, state, provided, accepts))
        provider, provided = index, definition.provides
    return result


def _variable_declaration_issues(workflow: Workflow) -> list[Issue]:
    issues: list[Issue] = []
    seen: set[str] = set()
    for variable in workflow.variables:
        name = variable.name
        if not NAME_PATTERN.match(name):
            text = f'The variable "{name}" has a bad name: use letters, digits, and underscores, starting with a letter.'
            issues.append(Issue(IssueCode.BAD_VARIABLE_NAME, text, variable=name))
        elif name in BUILTINS:
            text = f'The variable "{name}" has the name of a built-in variable.'
            issues.append(Issue(IssueCode.BAD_VARIABLE_NAME, text, variable=name))
        elif name in seen:
            text = f'The variable "{name}" is declared more than once.'
            issues.append(Issue(IssueCode.DUPLICATE_VARIABLE, text, variable=name))
        seen.add(name)
    return issues


def _reference_issues(
    index: int, action: Action, definition: ActionDefinition, known: set[str]
) -> list[Issue]:
    label = action_label(index, action, definition)
    issues: list[Issue] = []
    for field in definition.settings:
        value = action.settings.get(field.key)
        if not variables.is_substituted(field.type) or value is None:
            continue
        texts = (
            [value]
            if isinstance(value, str)
            else value
            if isinstance(value, list)
            else []
        )
        for text in texts:
            for name in variables.references(str(text)):
                if name not in known:
                    issues.append(
                        Issue(
                            IssueCode.UNKNOWN_VARIABLE,
                            f'{label}: "{field.label}" uses the unknown variable "{name}".',
                            index,
                            field.key,
                            name,
                        )
                    )
    return issues


def _mismatch_issues(workflow: Workflow, registry: Registry) -> list[Issue]:
    issues: list[Issue] = []
    for junction in junctions(workflow, registry):
        if (
            junction.state is not JunctionState.MISMATCH
            or junction.provider_index is None
        ):
            continue
        provider = workflow.actions[junction.provider_index]
        consumer = workflow.actions[junction.action_index]
        provided = junction.provided.value if junction.provided else "no"
        wanted = " or ".join(sorted(k.value for k in junction.accepts))
        provider_label = action_label(
            junction.provider_index, provider, registry.get(provider.definition)
        )
        consumer_label = action_label(
            junction.action_index, consumer, registry.get(consumer.definition)
        )
        issues.append(
            Issue(
                IssueCode.KIND_MISMATCH,
                f"{consumer_label} cannot use what {provider_label} provides "
                f"({provided} items, but it accepts only {wanted}).",
                junction.action_index,
            )
        )
    return issues


def _action_problems(
    index: int, action: Action, definition: ActionDefinition, workflow: Workflow
) -> list[Issue]:
    if definition.check is None:
        return []
    settings = {f.key: f.default for f in definition.settings} | dict(action.settings)
    label = action_label(index, action, definition)
    return [
        Issue(
            IssueCode.ACTION_PROBLEM,
            f"{label}: {problem.message}",
            index,
            blocks_run=problem.blocks_run,
        )
        for problem in definition.check(CheckInput(settings, workflow, index))
    ]


def check(
    workflow: Workflow,
    registry: Registry,
    types: Mapping[WorkflowType, TypeRules] | None = None,
    now: datetime | None = None,
) -> list[Issue]:
    """Every issue of the workflow; a workflow with a blocking issue does not run."""
    issues: list[Issue] = _variable_declaration_issues(workflow)
    known = {v.name for v in workflow.variables} | set(BUILTINS)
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
        issues.extend(_reference_issues(index, action, definition, known))
        issues.extend(_action_problems(index, action, definition, workflow))
    issues.extend(_mismatch_issues(workflow, registry))
    rules = (types or {}).get(workflow.type)
    if rules is not None:
        issues.extend(rules.check(workflow, now or datetime.now().astimezone()))
    return issues


def first_problem(issues: Sequence[Issue]) -> str:
    """The one-line summary used when a run is refused: first issue plus a count."""
    blocking = [i for i in issues if i.blocks_run]
    text = blocking[0].message
    if len(blocking) > 1:
        text += f" (and {len(blocking) - 1} more)"
    return text
