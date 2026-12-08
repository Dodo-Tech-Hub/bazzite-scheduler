"""A small JSON Schema validator for the keywords the shipped schemas use (research R7)."""

import json
import re
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

ANNOTATIONS = frozenset({"$schema", "$id", "title", "description", "$comment"})
SUPPORTED_KEYWORDS = ANNOTATIONS | {
    "$defs",
    "$ref",
    "type",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "enum",
    "const",
    "pattern",
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "multipleOf",
    "minItems",
    "maxItems",
    "uniqueItems",
    "oneOf",
}
EXPECTED = {
    "string": "a string",
    "integer": "a whole number",
    "number": "a number",
    "boolean": "true or false",
    "array": "a list",
    "object": "an object",
    "null": "null",
}
Schema = dict[str, Any]


@dataclass(frozen=True)
class SchemaProblem:
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path or 'the file'}: {self.message}"


@cache
def load_packaged(name: str) -> Schema:
    """Load `storage/schemas/<name>.schema.json` shipped in the package."""
    text = (
        resources.files("bazzite_scheduler.storage")
        .joinpath("schemas", f"{name}.schema.json")
        .read_text(encoding="utf-8")
    )
    loaded: Schema = json.loads(text)
    return loaded


def unsupported_keywords(schema: Schema) -> list[str]:
    """Keywords in `schema` (recursively) that `validate` would silently ignore."""
    found: list[str] = []
    for key, value in schema.items():
        if key not in SUPPORTED_KEYWORDS:
            found.append(key)
        elif key in {"properties", "$defs"}:
            for sub in value.values():
                found.extend(unsupported_keywords(sub))
        elif key in {"items", "additionalProperties"} and isinstance(value, dict):
            found.extend(unsupported_keywords(value))
        elif key == "oneOf":
            for sub in value:
                found.extend(unsupported_keywords(sub))
    return found


def validate(instance: Any, schema: Schema) -> SchemaProblem | None:
    """Return the first problem of `instance`, or None when it is valid."""
    return _check(instance, schema, schema, "")


def _is_type(instance: Any, name: str) -> bool:
    match name:
        case "string":
            return isinstance(instance, str)
        case "boolean":
            return isinstance(instance, bool)
        case "integer":
            if isinstance(instance, bool):
                return False
            return isinstance(instance, int) or (
                isinstance(instance, float) and instance.is_integer()
            )
        case "number":
            return isinstance(instance, int | float) and not isinstance(instance, bool)
        case "array":
            return isinstance(instance, list)
        case "object":
            return isinstance(instance, dict)
        case "null":
            return instance is None
    return False


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def _resolve(reference: str, root: Schema) -> Schema:
    prefix = "#/$defs/"
    if not reference.startswith(prefix):
        raise ValueError(f"Unsupported $ref {reference!r}")
    target: Schema = root["$defs"][reference[len(prefix) :]]
    return target


def _pattern_matches(pattern: str, text: str) -> bool:
    # Python's `$` also matches before a final newline, JSON Schema's does not.
    if pattern.endswith("$") and not pattern.endswith("\\$"):
        pattern = pattern[:-1] + r"\Z"
    return re.search(pattern, text) is not None


def _check(
    instance: Any, schema: Schema, root: Schema, path: str
) -> SchemaProblem | None:
    if "$ref" in schema:
        return _check(instance, _resolve(schema["$ref"], root), root, path)
    if "type" in schema and not _is_type(instance, schema["type"]):
        return SchemaProblem(path, f"expected {EXPECTED[schema['type']]}")
    if "const" in schema and (
        instance != schema["const"]
        or isinstance(instance, bool) != isinstance(schema["const"], bool)
    ):
        return SchemaProblem(path, f"must be {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        options = ", ".join(repr(v) for v in schema["enum"])
        return SchemaProblem(path, f"must be one of {options}")
    if "oneOf" in schema:
        matches = sum(
            _check(instance, sub, root, path) is None for sub in schema["oneOf"]
        )
        if matches != 1:
            reason = "matches no allowed form" if matches == 0 else "is ambiguous"
            return SchemaProblem(path, f"value {reason}")
    if isinstance(instance, str):
        problem = _check_string(instance, schema, path)
        if problem:
            return problem
    if _is_type(instance, "number"):
        problem = _check_number(instance, schema, path)
        if problem:
            return problem
    if isinstance(instance, list):
        return _check_array(instance, schema, root, path)
    if isinstance(instance, dict):
        return _check_object(instance, schema, root, path)
    return None


def _check_string(instance: str, schema: Schema, path: str) -> SchemaProblem | None:
    if "minLength" in schema and len(instance) < schema["minLength"]:
        return SchemaProblem(
            path, f"must have at least {schema['minLength']} characters"
        )
    if "maxLength" in schema and len(instance) > schema["maxLength"]:
        return SchemaProblem(
            path, f"must have at most {schema['maxLength']} characters"
        )
    if "pattern" in schema and not _pattern_matches(schema["pattern"], instance):
        return SchemaProblem(path, "has the wrong format")
    return None


def _check_number(instance: float, schema: Schema, path: str) -> SchemaProblem | None:
    if "minimum" in schema and instance < schema["minimum"]:
        return SchemaProblem(path, f"must be at least {schema['minimum']}")
    if "maximum" in schema and instance > schema["maximum"]:
        return SchemaProblem(path, f"must be at most {schema['maximum']}")
    if "multipleOf" in schema and instance % schema["multipleOf"] != 0:
        return SchemaProblem(path, f"must be a multiple of {schema['multipleOf']}")
    return None


def _check_array(
    instance: list[Any], schema: Schema, root: Schema, path: str
) -> SchemaProblem | None:
    if "minItems" in schema and len(instance) < schema["minItems"]:
        return SchemaProblem(path, f"must have at least {schema['minItems']} entries")
    if "maxItems" in schema and len(instance) > schema["maxItems"]:
        return SchemaProblem(path, f"must have at most {schema['maxItems']} entries")
    if schema.get("uniqueItems"):
        seen: list[Any] = []
        for entry in instance:
            if entry in seen:
                return SchemaProblem(path, "must not repeat an entry")
            seen.append(entry)
    if "items" in schema:
        for index, entry in enumerate(instance):
            problem = _check(entry, schema["items"], root, f"{path}[{index}]")
            if problem:
                return problem
    return None


def _check_object(
    instance: dict[str, Any], schema: Schema, root: Schema, path: str
) -> SchemaProblem | None:
    for name in schema.get("required", ()):
        if name not in instance:
            return SchemaProblem(path, f"is missing {name!r}")
    properties: Schema = schema.get("properties", {})
    for name, value in instance.items():
        if name in properties:
            problem = _check(value, properties[name], root, _join(path, name))
        elif schema.get("additionalProperties") is False:
            return SchemaProblem(path, f"has an unknown field {name!r}")
        elif isinstance(schema.get("additionalProperties"), dict):
            problem = _check(
                value, schema["additionalProperties"], root, _join(path, name)
            )
        else:
            continue
        if problem:
            return problem
    return None
