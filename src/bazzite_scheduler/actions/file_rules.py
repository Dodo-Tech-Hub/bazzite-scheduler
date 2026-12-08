"""Filter rules for Filter Files: parse one rule string and test a file against it (research A12).

A rule is `<property> <test> <value>`; the value is the rest of the string.
"""

import mimetypes
import os
import stat as stat_module
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ARCHIVE_EXTENSIONS = frozenset(
    {"zip", "7z", "rar", "tar", "gz", "tgz", "bz2", "xz", "zst"}
)
KINDS = ("folder", "image", "video", "audio", "text", "archive", "other")
UNITS = {"KB": 1000, "MB": 1000**2, "GB": 1000**3}
DAY = 86400.0

TESTS: dict[str, tuple[str, ...]] = {
    "name": ("contains", "not_contains", "starts_with", "ends_with", "is"),
    "extension": ("is", "is_not"),
    "kind": ("is", "is_not"),
    "size": ("more_than", "less_than"),
    "modified": ("more_than", "less_than"),
}


class RuleError(ValueError):
    """A rule does not parse; the message names the rule."""


@dataclass(frozen=True)
class Rule:
    prop: str
    test: str
    value: str
    number: float = 0.0  # bytes for size, days for modified


def parse(text: str) -> Rule:
    parts = text.split(" ", 2)
    if len(parts) < 3 or (not parts[2].strip() and parts[0] != "name"):
        raise RuleError(f'The rule "{text}" is not complete.')
    prop, test, value = parts
    if prop not in TESTS:
        raise RuleError(f'The rule "{text}" has an unknown property "{prop}".')
    if test not in TESTS[prop]:
        raise RuleError(f'The rule "{text}" has an unknown test "{test}".')
    if prop == "kind" and value not in KINDS:
        raise RuleError(f'The rule "{text}" has an unknown kind "{value}".')
    number = 0.0
    if prop == "size":
        amount, _, unit = value.partition(" ")
        if unit not in UNITS:
            raise RuleError(f'The rule "{text}" needs a size such as "10 MB".')
        try:
            number = float(amount) * UNITS[unit]
        except ValueError:
            raise RuleError(
                f'The rule "{text}" needs a size such as "10 MB".'
            ) from None
        if number < 0:
            raise RuleError(f'The rule "{text}" needs a size such as "10 MB".')
    if prop == "modified":
        if not value.isdecimal():
            raise RuleError(f'The rule "{text}" needs a whole number of days.')
        number = float(value)
    return Rule(prop, test, value, number)


def kind_of(path: Path, mode: int) -> str:
    if stat_module.S_ISDIR(mode):
        return "folder"
    if path.suffix[1:].casefold() in ARCHIVE_EXTENSIONS:
        return "archive"
    mime = mimetypes.guess_type(path.name)[0] or ""
    for prefix in ("image", "video", "audio", "text"):
        if mime.startswith(prefix + "/"):
            return prefix
    return "other"


def matches(rule: Rule, path: Path, info: os.stat_result, started: float) -> bool:
    """Does the item at `path` (with `info` from one `os.stat`) satisfy `rule`?"""
    name = path.name.casefold()
    value = rule.value.casefold()
    tests: dict[tuple[str, str], Callable[[], bool]] = {
        ("name", "contains"): lambda: value in name,
        ("name", "not_contains"): lambda: value not in name,
        ("name", "starts_with"): lambda: name.startswith(value),
        ("name", "ends_with"): lambda: name.endswith(value),
        ("name", "is"): lambda: name == value,
        ("extension", "is"): lambda: path.suffix[1:].casefold() == value,
        ("extension", "is_not"): lambda: path.suffix[1:].casefold() != value,
        ("kind", "is"): lambda: kind_of(path, info.st_mode) == rule.value,
        ("kind", "is_not"): lambda: kind_of(path, info.st_mode) != rule.value,
        ("size", "more_than"): lambda: info.st_size > rule.number,
        ("size", "less_than"): lambda: info.st_size < rule.number,
        ("modified", "more_than"): lambda: started - info.st_mtime > rule.number * DAY,
        ("modified", "less_than"): lambda: started - info.st_mtime < rule.number * DAY,
    }
    return tests[(rule.prop, rule.test)]()
