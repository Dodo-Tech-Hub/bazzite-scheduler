"""Filter rule parser and matchers (spec US2)."""

import os
from pathlib import Path

import pytest

from bazzite_scheduler.actions.file_rules import RuleError, matches, parse

NOW = 1_800_000_000.0


def make(
    tmp_path: Path, name: str, size: int = 0, age_days: float = 0
) -> tuple[Path, os.stat_result]:
    path = tmp_path / name
    path.write_bytes(b"x" * size)
    os.utime(path, (NOW - age_days * 86400, NOW - age_days * 86400))
    return path, os.stat(path)


def test_the_value_is_the_rest_of_the_string() -> None:
    rule = parse("name contains my  holiday photo")
    assert rule.value == "my  holiday photo"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "name",
        "name contains",
        "colour is red",
        "name looks_like x",
        "kind is spaceship",
        "size more_than 10",
        "size more_than ten MB",
        "size more_than 10 TB",
        "modified more_than soon",
        "modified more_than 1.5",
    ],
)
def test_an_unparsable_rule_raises_naming_the_rule(text: str) -> None:
    with pytest.raises(RuleError) as error:
        parse(text)
    assert f'"{text}"' in str(error.value)


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        ("name contains REPORT", True),
        ("name not_contains report", False),
        ("name starts_with annual", True),
        ("name ends_with .PDF", True),
        ("name is annual report.pdf", True),
        ("extension is PDF", True),
        ("extension is_not pdf", False),
    ],
)
def test_name_and_extension_ignore_case(
    tmp_path: Path, rule: str, expected: bool
) -> None:
    path, info = make(tmp_path, "Annual Report.pdf")
    assert matches(parse(rule), path, info, NOW) is expected


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("a.png", "image"),
        ("a.mp4", "video"),
        ("a.mp3", "audio"),
        ("a.txt", "text"),
        ("a.tar", "archive"),
        ("a.ZIP", "archive"),
        ("a.unknownext", "other"),
    ],
)
def test_kind_by_mime_type_and_archive_list(
    tmp_path: Path, name: str, kind: str
) -> None:
    path, info = make(tmp_path, name)
    assert matches(parse(f"kind is {kind}"), path, info, NOW)
    assert not matches(parse(f"kind is_not {kind}"), path, info, NOW)


def test_folder_kind(tmp_path: Path) -> None:
    folder = tmp_path / "d.png"
    folder.mkdir()
    assert matches(parse("kind is folder"), folder, os.stat(folder), NOW)


def test_size_uses_decimal_units(tmp_path: Path) -> None:
    path, info = make(tmp_path, "s", size=1500)
    assert matches(parse("size more_than 1 KB"), path, info, NOW)
    assert matches(parse("size less_than 1.6 KB"), path, info, NOW)
    assert not matches(parse("size more_than 2 KB"), path, info, NOW)


def test_modified_counts_days_before_the_run_start(tmp_path: Path) -> None:
    path, info = make(tmp_path, "m", age_days=40)
    assert matches(parse("modified more_than 30"), path, info, NOW)
    assert not matches(parse("modified less_than 30"), path, info, NOW)
