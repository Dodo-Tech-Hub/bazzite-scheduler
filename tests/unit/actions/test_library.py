"""The library equals contracts/actions.md: ids, kinds, flags, settings, and touches (spec SC-005, FR-001)."""

import re
from pathlib import Path

import pytest

from bazzite_scheduler.actions import DEFINITIONS, TEST_DEFINITIONS, load_registry
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    FieldType,
    PathOperation,
    SettingField,
    TouchKind,
)
from bazzite_scheduler.engine.model import Kind

CONTRACT = (
    Path(__file__).resolve().parents[3]
    / "specs/002-action-library/contracts/actions.md"
)
TEXT = CONTRACT.read_text(encoding="utf-8")
CATEGORIES = [
    "Files and Folders",
    "Text",
    "Internet",
    "Apps and System",
    "Utilities",
    "Notifications and Dialogs",
    "Flow Control",
    "Variables",
]


def table_after(heading: str) -> list[list[str]]:
    section = TEXT.split(heading, 1)[1]
    rows = []
    for line in section.splitlines()[1:]:
        if (
            line.startswith("|")
            and not line.startswith("|--")
            and not line.startswith("| #")
        ):
            rows.append([c.strip() for c in line.strip("|").split("|")])
        elif rows and not line.startswith("|"):
            break
    return rows


DEFINITION_ROWS = table_after("## Definitions")
SETTING_ROWS = table_after("## Settings schema (compact)")
TOUCH_ROWS = table_after("## Touches")


def row_numbers(cell: str) -> list[int]:
    numbers: list[int] = []
    for part in cell.split(","):
        low, _, high = part.partition(" to ")
        numbers.extend(range(int(low), int(high or low) + 1))
    return numbers


def kinds(cell: str) -> tuple[frozenset[Kind], bool]:
    found = re.findall(r"`(\w+)`", cell)
    return frozenset(Kind(k) for k in found), cell.endswith("opt")


def test_there_are_23_definitions_in_contract_order() -> None:
    assert len(DEFINITION_ROWS) == len(DEFINITIONS) == 23
    assert [d.id for d in DEFINITIONS] == [r[1].strip("`") for r in DEFINITION_ROWS]
    assert {d.id for d in TEST_DEFINITIONS}.isdisjoint(d.id for d in DEFINITIONS)


def test_categories_are_in_library_order() -> None:
    used = list(dict.fromkeys(d.category for d in DEFINITIONS))
    assert used == CATEGORIES


@pytest.mark.parametrize("row", DEFINITION_ROWS, ids=lambda r: r[1])
def test_the_row_matches_the_definition(row: list[str]) -> None:
    definition = DEFINITIONS[int(row[0]) - 1]
    assert definition.id == row[1].strip("`")
    assert (definition.name, definition.category, definition.version) == (
        row[2],
        row[3],
        1,
    )
    assert dict(definition.upgrades) == {}
    accepts, optional = kinds(row[4])
    assert definition.accepts == accepts and definition.input_optional is optional
    provides = row[5].replace("**", "")
    expected = (
        None
        if provides.startswith("`None`") or provides.startswith("None")
        else Kind(re.findall(r"`(\w+)`", provides)[0])
    )
    assert definition.provides == expected
    person = row[6]
    assert definition.needs_person is (person == "yes")
    assert (definition.needs_person_when is not None) is person.startswith("when")
    assert definition.runs_on_host is (row[7] == "yes")
    assert definition.can_show_when_run is (row[8].replace("*", "") == "yes")


def test_every_description_part_is_present() -> None:
    for definition in DEFINITIONS:
        text = definition.description
        assert text.summary and text.input and text.result and text.options, (
            definition.id
        )
        assert definition.keywords, definition.id


def test_show_when_run_is_off_only_for_the_two_questions() -> None:
    assert [d.id for d in DEFINITIONS if not d.can_show_when_run] == [
        "dialogs.confirm",
        "dialogs.ask-text",
    ]


TOKEN = re.compile(r"^(\w+)(\*?): (.+?) = (.+?)(?: \[when (\w+)=(\w+)\])?$")


def parse_default(text: str) -> object:
    if text.startswith("<"):
        return ...
    if text == "[]":
        return []
    if text in ("true", "false"):
        return text == "true"
    if text.startswith('"'):
        return text.strip('"')
    return int(text) if re.fullmatch(r"-?\d+", text) else text


def check_type(field: SettingField, kind: str) -> None:
    name = kind.split("(")[0]
    assert field.type is FieldType(name), field.key
    if name == "choice":
        assert [o.value for o in field.options] == [
            v.strip() for v in kind[7:-1].split(",")
        ], field.key
    if name == "number":
        parts = [p.strip() for p in kind[7:-1].split(",")]
        assert field.integer is ("int" in parts), field.key
        for part in parts:
            if part.startswith("min "):
                assert field.minimum == int(part[4:])
            if ".." in part:
                low, high = part.split("..")
                assert (field.minimum, field.maximum) == (int(low), int(high))
            if part == "seconds":
                assert field.unit == "seconds"


@pytest.mark.parametrize("row", SETTING_ROWS, ids=lambda r: r[0])
def test_settings_match_the_schema(row: list[str]) -> None:
    tokens = re.findall(r"`([^`]+)`", row[1])
    for number in row_numbers(row[0]):
        definition = DEFINITIONS[number - 1]
        keys = [m.group(1) for t in tokens if (m := TOKEN.match(t))]
        assert [f.key for f in definition.settings] == keys, definition.id
        for field, token in zip(definition.settings, tokens, strict=True):
            match = TOKEN.match(token)
            assert match, token
            _, required, kind, default, when_key, when_value = match.groups()
            assert field.required is bool(required), (definition.id, field.key)
            check_type(field, kind)
            expected = parse_default(default)
            if expected is not ...:
                assert field.default == expected, (definition.id, field.key)
            assert field.shown_when == ((when_key, when_value) if when_key else None), (
                definition.id,
                field.key,
            )


OPERATIONS = {
    "read": PathOperation.READ,
    "write": PathOperation.WRITE,
    "move": PathOperation.MOVE,
}


def parse_touch(text: str) -> tuple[TouchKind, PathOperation | None]:
    parts = [p.strip() for p in text.split(";")[0].split(",")]
    kind = TouchKind(parts[0])
    if kind is not TouchKind.PATH:
        return kind, None
    operation = parts[1]
    return (
        kind,
        PathOperation.MOVE_TO_TRASH
        if operation == "move to trash"
        else OPERATIONS[operation],
    )


@pytest.mark.parametrize("row", TOUCH_ROWS, ids=lambda r: r[0])
def test_touches_match_the_table(row: list[str]) -> None:
    for number in row_numbers(row[0]):
        definition = DEFINITIONS[number - 1]
        expected = {
            m.group(1): parse_touch(m.group(2).strip())
            for m in re.finditer(r"`(\w+)`: ([a-z ,]+?)(?:;|$)", row[1])
            if m.group(1) != "script"
        }
        actual = {
            f.key: (f.touch.kind, f.touch.operation)
            for f in definition.settings
            if f.touch
        }
        assert actual == expected, definition.id
        if row[2] == "none":
            assert definition.input_touch is None, definition.id
        else:
            assert definition.input_touch is not None, definition.id
            assert (
                definition.input_touch.kind,
                definition.input_touch.operation,
            ) == parse_touch(row[2]), definition.id


def test_the_shell_script_lists_its_shell_as_a_command_touch() -> None:
    shell = next(d for d in DEFINITIONS if d.id == "utilities.shell-script")
    field = next(f for f in shell.settings if f.key == "shell")
    assert field.touch is not None and field.touch.kind is TouchKind.COMMAND


def test_registry_accepts_every_definition(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BAZZITE_SCHEDULER_TEST_ACTIONS", "1")
    assert load_registry() is not None


def test_every_definition_is_an_action_definition() -> None:
    assert all(isinstance(d, ActionDefinition) for d in DEFINITIONS)
