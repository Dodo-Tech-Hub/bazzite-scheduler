"""Read Text File (spec US4)."""

from pathlib import Path

import pytest

from bazzite_scheduler.actions.text import READ_FILE
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def given(*paths: Path) -> ItemList:
    return ItemList.of(Kind.FILE, [str(p) for p in paths])


def test_lines_without_an_empty_item_for_the_last_break(
    work: Path, ctx: FakeRunContext
) -> None:
    (work / "a.txt").write_text("one\ntwo\n\nfour\n", encoding="utf-8")
    result = call(READ_FILE, ctx, given(work / "a.txt"))
    assert result == ItemList.of(Kind.TEXT, ["one", "two", "", "four"])


def test_one_item_per_file(work: Path, ctx: FakeRunContext) -> None:
    (work / "a.txt").write_text("1\n2\n")
    (work / "b.txt").write_text("3")
    result = call(READ_FILE, ctx, given(work / "a.txt", work / "b.txt"), output="file")
    assert result == ItemList.of(Kind.TEXT, ["1\n2\n", "3"])


def test_not_utf8_fails(work: Path, ctx: FakeRunContext) -> None:
    (work / "b.bin").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ActionError, match="is not UTF-8 text"):
        call(READ_FILE, ctx, given(work / "b.bin"))


def test_a_big_file_fails_before_reading(work: Path, ctx: FakeRunContext) -> None:
    with open(work / "big", "wb") as big:
        big.truncate(10_000_001)
    with pytest.raises(ActionError, match="is larger than 10 MB"):
        call(READ_FILE, ctx, given(work / "big"))


def test_a_folder_and_a_missing_file_fail(work: Path, ctx: FakeRunContext) -> None:
    with pytest.raises(ActionError, match="is a folder"):
        call(READ_FILE, ctx, given(work))
    with pytest.raises(ActionError, match="does not exist"):
        call(READ_FILE, ctx, given(work / "nope"))
