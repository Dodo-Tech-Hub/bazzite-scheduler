import json
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.storage import schema

CONTRACTS = Path(__file__).resolve().parents[2] / "specs/001-workflow-core/contracts"


def problem(instance: Any, definition: dict[str, Any]) -> str | None:
    found = schema.validate(instance, definition)
    return None if found is None else str(found)


@pytest.mark.parametrize(
    ("definition", "good", "bad"),
    [
        ({"type": "string"}, "a", 1),
        ({"type": "integer"}, 3, 3.5),
        ({"type": "number"}, 3.5, "3"),
        ({"type": "boolean"}, True, 1),
        ({"type": "array"}, [], {}),
        ({"type": "object"}, {}, []),
        ({"type": "null"}, None, 0),
        ({"enum": ["a", 2]}, 2, "b"),
        ({"const": 1}, 1, 2),
        ({"type": "string", "pattern": "^a+$"}, "aa", "ab"),
        ({"type": "string", "minLength": 2}, "ab", "a"),
        ({"type": "string", "maxLength": 2}, "ab", "abc"),
        ({"type": "integer", "minimum": 2}, 2, 1),
        ({"type": "integer", "maximum": 2}, 2, 3),
        ({"type": "integer", "multipleOf": 5}, 10, 12),
        ({"type": "array", "minItems": 1}, [1], []),
        ({"type": "array", "maxItems": 1}, [1], [1, 2]),
        ({"type": "array", "uniqueItems": True}, [1, 2], [1, 1]),
        ({"type": "array", "items": {"type": "string"}}, ["a"], ["a", 1]),
        (
            {"oneOf": [{"type": "string"}, {"type": "number"}]},
            "a",
            None,
        ),
    ],
)
def test_each_keyword(definition: dict[str, Any], good: Any, bad: Any) -> None:
    assert problem(good, definition) is None
    assert problem(bad, definition) is not None


def test_one_of_requires_exactly_one_match() -> None:
    definition = {"oneOf": [{"type": "number"}, {"type": "integer"}]}
    assert problem(1, definition) is not None


def test_object_rules() -> None:
    definition = {
        "type": "object",
        "required": ["a"],
        "additionalProperties": False,
        "properties": {"a": {"type": "string"}},
    }
    assert problem({"a": "x"}, definition) is None
    assert "a" in (problem({}, definition) or "")
    assert "b" in (problem({"a": "x", "b": 1}, definition) or "")
    assert problem({"a": 1}, definition) == "a: expected a string"


def test_additional_properties_as_schema() -> None:
    definition = {"type": "object", "additionalProperties": {"type": "integer"}}
    assert problem({"x": 1}, definition) is None
    assert problem({"x": "1"}, definition) == "x: expected a whole number"


def test_ref_to_local_defs() -> None:
    definition = {
        "$defs": {"n": {"type": "integer"}},
        "type": "array",
        "items": {"$ref": "#/$defs/n"},
    }
    assert problem([1, 2], definition) is None
    assert problem([1, "x"], definition) == "[1]: expected a whole number"


def test_bool_is_not_a_number() -> None:
    assert problem(True, {"type": "number"}) is not None
    assert problem(True, {"type": "integer"}) is not None


def test_annotations_are_ignored() -> None:
    definition = {"$schema": "x", "$id": "y", "title": "t", "description": "d"}
    assert problem(1, definition) is None


def test_first_problem_carries_a_json_path() -> None:
    definition = {
        "type": "object",
        "properties": {
            "actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"settings": {"type": "object"}},
                },
            }
        },
    }
    document = {"actions": [{"settings": {}}, {"settings": {}}, {"settings": 3}]}
    found = schema.validate(document, definition)
    assert found is not None
    assert found.path == "actions[2].settings"
    assert str(found) == "actions[2].settings: expected an object"


def test_root_problem_has_a_readable_path() -> None:
    found = schema.validate(1, {"type": "string"})
    assert found is not None
    assert str(found) == "the file: expected a string"


def test_pattern_end_anchor_does_not_allow_a_trailing_newline() -> None:
    definition = {"type": "string", "pattern": "^[a-z]+$"}
    assert problem("abc", definition) is None
    assert problem("abc\n", definition) is not None


def test_unsupported_keywords_are_reported() -> None:
    assert schema.unsupported_keywords({"type": "string", "format": "uuid"}) == [
        "format"
    ]
    nested: dict[str, Any] = {"properties": {"a": {"allOf": []}}}
    assert schema.unsupported_keywords(nested) == ["allOf"]


@pytest.mark.parametrize(
    "name", sorted(p.name for p in CONTRACTS.glob("*.schema.json"))
)
def test_contract_schemas_use_only_supported_keywords(name: str) -> None:
    definition = json.loads((CONTRACTS / name).read_text(encoding="utf-8"))
    assert schema.unsupported_keywords(definition) == []
