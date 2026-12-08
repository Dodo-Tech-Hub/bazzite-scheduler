"""The review summary: what a workflow does and touches, shown before the first run (FR-055, FR-072)."""

from collections.abc import Mapping
from dataclasses import dataclass

from bazzite_scheduler.engine.checks import action_name
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    FieldType,
    PathOperation,
    SettingField,
    Touch,
    TouchKind,
)
from bazzite_scheduler.engine.hooks import TypeRules
from bazzite_scheduler.engine.model import Action, Workflow, WorkflowType
from bazzite_scheduler.engine.redact import HIDDEN
from bazzite_scheduler.engine.registry import Registry

MANUAL_LINE = "Runs when you press Run or from the command line."
ALWAYS_LISTED = frozenset(
    {
        FieldType.SCRIPT,
        FieldType.COMMAND,
        FieldType.FILE,
        FieldType.FOLDER,
        FieldType.PATH_LIST,
        FieldType.APP,
        FieldType.WORKFLOW,
    }
)


@dataclass(frozen=True)
class ReviewTouch:
    label: str
    field_type: FieldType
    value: str
    kind: TouchKind | None = None
    operation: PathOperation | None = None

    @property
    def permanent(self) -> bool:
        return self.operation is PathOperation.DELETE_PERMANENTLY


@dataclass(frozen=True)
class ReviewEntry:
    index: int
    name: str
    runs_on_host: bool
    needs_person: bool
    touches: tuple[ReviewTouch, ...]
    input_touch: Touch | None = None


@dataclass(frozen=True)
class ReviewSummary:
    entries: tuple[ReviewEntry, ...]
    trigger_line: str


def _text(value: object) -> str:
    if isinstance(value, list | tuple):
        return ", ".join(str(v) for v in value)
    return "" if value is None else str(value)


def _operation(touch: Touch, settings: Mapping[str, object]) -> PathOperation | None:
    if touch.when is not None:
        key, expected, operation = touch.when
        if settings.get(key) == expected:
            return operation
    return touch.operation


def _touches(definition: ActionDefinition, action: Action) -> tuple[ReviewTouch, ...]:
    settings = {f.key: f.default for f in definition.settings} | dict(action.settings)
    found: list[ReviewTouch] = []
    for field in definition.settings:
        if field.type not in ALWAYS_LISTED and field.touch is None:
            continue
        found.append(_touch(field, settings))
    return tuple(found)


def _touch(field: SettingField, settings: Mapping[str, object]) -> ReviewTouch:
    value = HIDDEN if field.secret else _text(settings.get(field.key))
    touch = field.touch
    return ReviewTouch(
        field.label,
        field.type,
        value,
        touch.kind if touch else None,
        _operation(touch, settings) if touch else None,
    )


def _needs_person(definition: ActionDefinition, action: Action) -> bool:
    if definition.needs_person or action.show_when_run:
        return True
    if definition.needs_person_when is None:
        return False
    key, expected = definition.needs_person_when
    default = next((f.default for f in definition.settings if f.key == key), None)
    return bool(action.settings.get(key, default) == expected)


def review_summary(
    workflow: Workflow,
    registry: Registry,
    types: Mapping[WorkflowType, TypeRules] | None = None,
) -> ReviewSummary:
    entries: list[ReviewEntry] = []
    for index, action in enumerate(workflow.actions):
        if action.disabled:
            continue
        definition = registry.get(action.definition)
        if definition is None:
            entries.append(
                ReviewEntry(index, action_name(action, None), False, False, ())
            )
            continue
        settings = {f.key: f.default for f in definition.settings} | dict(
            action.settings
        )
        input_touch = definition.input_touch
        if input_touch is not None:
            input_touch = Touch(
                input_touch.kind, _operation(input_touch, settings), None
            )
        entries.append(
            ReviewEntry(
                index,
                action_name(action, definition),
                definition.runs_on_host,
                _needs_person(definition, action),
                _touches(definition, action),
                input_touch,
            )
        )
    rules = (types or {}).get(workflow.type)
    if rules is not None:
        line = rules.review_line(workflow)
    elif workflow.type is WorkflowType.MANUAL:
        line = MANUAL_LINE
    else:
        line = f"Starts automatically ({workflow.type.value})."
    return ReviewSummary(tuple(entries), line)
