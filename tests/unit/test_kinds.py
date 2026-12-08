from pathlib import Path

import pytest

from bazzite_scheduler.engine import kinds
from bazzite_scheduler.engine.kinds import ConversionError, Step
from bazzite_scheduler.engine.model import ItemList, Kind

TEXT, FILE, URL, ANY = Kind.TEXT, Kind.FILE, Kind.URL, Kind.ANY


@pytest.mark.parametrize(
    ("provided", "accepts", "expected"),
    [
        (TEXT, {TEXT}, Step.PASS),
        (FILE, {FILE}, Step.PASS),
        (URL, {URL}, Step.PASS),
        (TEXT, {ANY}, Step.PASS),
        (FILE, {ANY}, Step.PASS),
        (URL, {ANY}, Step.PASS),
        (ANY, {FILE}, Step.PASS),
        (FILE, {TEXT}, Step.RELABEL),
        (URL, {TEXT}, Step.RELABEL),
        (TEXT, {FILE}, Step.CONVERT),
        (TEXT, {URL}, Step.CONVERT),
        (FILE, {URL}, Step.MISMATCH),
        (URL, {FILE}, Step.MISMATCH),
        (URL, {FILE, URL}, Step.PASS),
        (TEXT, {TEXT, FILE}, Step.PASS),
        (FILE, {TEXT, URL}, Step.RELABEL),
    ],
)
def test_decision_table(provided: Kind, accepts: set[Kind], expected: Step) -> None:
    assert kinds.resolve(provided, frozenset(accepts)).step is expected


def test_convert_target_is_reported() -> None:
    assert kinds.resolve(TEXT, frozenset({FILE})).target is FILE
    assert kinds.resolve(TEXT, frozenset({URL})).target is URL
    assert kinds.resolve(FILE, frozenset({TEXT})).target is TEXT


def test_text_to_file_skips_empty_lines_and_resolves_relative_paths(
    tmp_path: Path,
) -> None:
    items = ItemList.of(TEXT, ["/tmp/a", "", "b/c.txt"])
    result = kinds.convert(items, FILE, tmp_path)
    assert result.kind is FILE
    assert result.values == ("/tmp/a", str(tmp_path / "b/c.txt"))


def test_text_to_url_keeps_addresses_and_skips_empty_lines(tmp_path: Path) -> None:
    items = ItemList.of(TEXT, ["https://example.com/a", "", "mailto:x@example.com"])
    result = kinds.convert(items, URL, tmp_path)
    assert result.kind is URL
    assert result.values == ("https://example.com/a", "mailto:x@example.com")


def test_text_to_url_names_the_bad_line(tmp_path: Path) -> None:
    items = ItemList.of(TEXT, ["https://example.com", "example.com/a"])
    with pytest.raises(ConversionError, match="Line 2"):
        kinds.convert(items, URL, tmp_path)


def test_relabel_keeps_the_values() -> None:
    items = ItemList.of(FILE, ["/a", "/b"])
    assert kinds.relabel(items) == ItemList.of(TEXT, ["/a", "/b"])
