"""The action registry: build from definitions, check load rules, look up (FR-017 to FR-020)."""

import dataclasses
import re
from collections.abc import Iterable

from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    FieldType,
    Option,
    SettingField,
)

ID_PATTERN = re.compile(r"^[a-z][a-z0-9]*(\.[a-z][a-z0-9-]*)+$")
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
IF_NOBODY_CAN_ANSWER = "if_nobody_can_answer"

STRING_TYPES = {
    FieldType.TEXT,
    FieldType.MULTILINE_TEXT,
    FieldType.SCRIPT,
    FieldType.COMMAND,
    FieldType.FILE,
    FieldType.FOLDER,
    FieldType.VARIABLE,
    FieldType.APP,
    FieldType.WORKFLOW,
}
LIST_TYPES = {FieldType.TEXT_LIST, FieldType.PATH_LIST, FieldType.FILE_RULES}


class RegistryError(ValueError):
    """A definition breaks a load rule: a developer error, named by definition id."""


def _default_matches(field: SettingField) -> bool:
    value = field.default
    if field.type in STRING_TYPES:
        return isinstance(value, str)
    if field.type in LIST_TYPES:
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    if field.type is FieldType.NUMBER:
        return isinstance(value, int | float) and not isinstance(value, bool)
    if field.type is FieldType.SWITCH:
        return isinstance(value, bool)
    return isinstance(value, str) and value in {o.value for o in field.options}


def _check_field(definition: ActionDefinition, field: SettingField) -> None:
    where = f"{definition.id}: setting {field.key!r}"
    if not KEY_PATTERN.match(field.key):
        raise RegistryError(f"{where} has a bad key")
    if field.options and field.type is not FieldType.CHOICE:
        raise RegistryError(f"{where} has options but is not a choice")
    if field.type is FieldType.CHOICE and not field.options:
        raise RegistryError(f"{where} is a choice with no options")
    if field.secret and field.type is not FieldType.TEXT:
        raise RegistryError(f"{where} is secret but not a text field")
    if not _default_matches(field):
        raise RegistryError(f"{where} has a default that does not fit its type")


def _check(definition: ActionDefinition) -> None:
    name = definition.id
    if not ID_PATTERN.match(name):
        raise RegistryError(f"{name}: the id must look like 'files.copy'")
    if not definition.name.strip():
        raise RegistryError(f"{name}: name is required")
    if not definition.category.strip():
        raise RegistryError(f"{name}: category is required")
    if not definition.description.summary.strip():
        raise RegistryError(f"{name}: description summary is required")
    if definition.version < 1:
        raise RegistryError(f"{name}: version must be at least 1")
    if definition.needs_person and definition.needs_person_when is not None:
        raise RegistryError(f"{name}: needs_person and needs_person_when are exclusive")
    if any(step >= definition.version for step in definition.upgrades):
        raise RegistryError(f"{name}: an upgrade step is not below the version")
    for older in range(1, definition.version):
        if older not in definition.upgrades:
            raise RegistryError(f"{name}: there is no upgrade from version {older}")
    keys = [f.key for f in definition.settings]
    for key in keys:
        if keys.count(key) > 1:
            raise RegistryError(f"{name}: setting {key!r} is declared twice")
    if IF_NOBODY_CAN_ANSWER in keys:
        raise RegistryError(
            f"{name}: {IF_NOBODY_CAN_ANSWER!r} is added by the registry"
        )
    for field in definition.settings:
        _check_field(definition, field)
        automatic = IF_NOBODY_CAN_ANSWER if _wants_person_setting(definition) else None
        if field.shown_when is not None and field.shown_when[0] not in (
            *keys,
            automatic,
        ):
            raise RegistryError(
                f"{name}: setting {field.key!r} depends on an unknown setting"
            )
    if (
        definition.needs_person_when is not None
        and definition.needs_person_when[0] not in keys
    ):
        raise RegistryError(f"{name}: needs_person_when names an unknown setting")


def _wants_person_setting(definition: ActionDefinition) -> bool:
    return (
        definition.needs_person
        or definition.needs_person_when is not None
        or definition.can_show_when_run
    )


def _with_automatic_settings(definition: ActionDefinition) -> ActionDefinition:
    if not _wants_person_setting(definition):
        return definition
    extra = SettingField(
        key=IF_NOBODY_CAN_ANSWER,
        label="If nobody can answer",
        type=FieldType.CHOICE,
        default="fail",
        options=(
            Option("fail", "Fail the run"),
            Option("use_default", "Use the default answer"),
        ),
    )
    return dataclasses.replace(definition, settings=(*definition.settings, extra))


class Registry:
    def __init__(self, definitions: Iterable[ActionDefinition]) -> None:
        self._by_id: dict[str, ActionDefinition] = {}
        for definition in definitions:
            if definition.id in self._by_id:
                raise RegistryError(f"{definition.id}: this id is used twice")
            _check(definition)
            self._by_id[definition.id] = _with_automatic_settings(definition)

    def get(self, definition_id: str) -> ActionDefinition | None:
        return self._by_id.get(definition_id)

    def all(self) -> list[ActionDefinition]:
        return sorted(self._by_id.values(), key=lambda d: d.name.casefold())

    def by_category(self, category: str) -> list[ActionDefinition]:
        return [d for d in self.all() if d.category == category]
