"""New Text File (spec US1)."""

from pathlib import Path

import pytest

from bazzite_scheduler.actions.text import NEW_FILE
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def text(*values: str, kind: Kind = Kind.TEXT) -> ItemList:
    return ItemList.of(kind, list(values))


def test_one_line_per_item(work: Path, ctx: FakeRunContext) -> None:
    result = call(NEW_FILE, ctx, text("é", "b"), file_name="n.txt", save_in=str(work))
    assert result.values == (str(work / "n.txt"),)
    assert (work / "n.txt").read_bytes() == "é\nb\n".encode()


def test_file_and_url_items_are_written_as_given(
    work: Path, ctx: FakeRunContext
) -> None:
    call(NEW_FILE, ctx, text("/a/b", kind=Kind.FILE), file_name="f", save_in=str(work))
    call(
        NEW_FILE,
        ctx,
        text("https://x.y", kind=Kind.URL),
        file_name="u",
        save_in=str(work),
    )
    assert (work / "f").read_text() == "/a/b\n"
    assert (work / "u").read_text() == "https://x.y\n"


def test_empty_input_makes_an_empty_file(work: Path, ctx: FakeRunContext) -> None:
    call(NEW_FILE, ctx, file_name="e", save_in=str(work))
    assert (work / "e").read_text() == ""


def test_slash_in_the_name_fails(work: Path, ctx: FakeRunContext) -> None:
    with pytest.raises(ActionError):
        call(NEW_FILE, ctx, file_name="a/b", save_in=str(work))


def test_append(work: Path, ctx: FakeRunContext) -> None:
    call(NEW_FILE, ctx, text("1"), file_name="n", save_in=str(work))
    call(NEW_FILE, ctx, text("2"), file_name="n", save_in=str(work), if_exists="append")
    assert (work / "n").read_text() == "1\n2\n"


def test_every_if_exists_choice(work: Path, ctx: FakeRunContext) -> None:
    base = {"file_name": "n", "save_in": str(work)}
    call(NEW_FILE, ctx, text("1"), **base)
    kept = call(NEW_FILE, ctx, text("2"), **base)
    assert kept.values == (str(work / "n (2)"),)
    assert call(NEW_FILE, ctx, text("3"), if_exists="skip", **base) == ItemList.empty()
    with pytest.raises(ActionError):
        call(NEW_FILE, ctx, text("3"), if_exists="fail", **base)
    call(NEW_FILE, ctx, text("4"), if_exists="replace", **base)
    assert (work / "n").read_text() == "4\n"


def test_default_folder_is_the_documents_folder() -> None:
    field = next(f for f in NEW_FILE.settings if f.key == "save_in")
    assert field.default == "${documents_folder}"
