"""Create Archive (spec US1)."""

import zipfile
from pathlib import Path

import pytest

from bazzite_scheduler.actions import files
from bazzite_scheduler.actions.files import ARCHIVE
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from tests.unit.actions.conftest import FakeRunContext, call


def items(*paths: Path) -> ItemList:
    return ItemList.of(Kind.FILE, [str(p) for p in paths])


def names(path: str) -> list[str]:
    with zipfile.ZipFile(path) as archive:
        return sorted(archive.namelist())


def test_zip_is_added_once_and_case_is_ignored(work: Path, ctx: FakeRunContext) -> None:
    (work / "a.txt").write_text("a")
    one = call(ARCHIVE, ctx, items(work / "a.txt"), name="saves")
    two = call(
        ARCHIVE, ctx, items(work / "a.txt"), name="Saves.ZIP", if_exists="replace"
    )
    assert one.values == (str(work / "saves.zip"),)
    assert two.values == (str(work / "Saves.ZIP"),)


def test_first_item_folder_versus_folder(work: Path, ctx: FakeRunContext) -> None:
    (work / "a.txt").write_text("a")
    other = work / "out"
    result = call(
        ARCHIVE, ctx, items(work / "a.txt"), save_in="folder", folder=str(other)
    )
    assert result.values == (str(other / "Archive.zip"),)


def test_files_and_folders_keep_relative_paths(work: Path, ctx: FakeRunContext) -> None:
    (work / "d" / "sub").mkdir(parents=True)
    (work / "d" / "sub" / "f.txt").write_text("f")
    (work / "a.txt").write_text("a")
    result = call(ARCHIVE, ctx, items(work / "a.txt", work / "d"))
    assert names(result.values[0]) == ["a.txt", "d/", "d/sub/", "d/sub/f.txt"]


def test_duplicate_names_use_the_parent_folder(work: Path, ctx: FakeRunContext) -> None:
    for folder in ("x", "y"):
        (work / folder).mkdir()
        (work / folder / "n.txt").write_text(folder)
    result = call(ARCHIVE, ctx, items(work / "x" / "n.txt", work / "y" / "n.txt"))
    assert names(result.values[0]) == ["x/n.txt", "y/n.txt"]


def test_same_parent_and_name_gets_a_number(work: Path) -> None:
    assert files._arc_names([work / "a" / "n.txt", work / "a" / "n.txt"]) == [
        "a/n.txt",
        "a/n (2).txt",
    ]


def test_empty_input_makes_no_archive_and_warns(
    work: Path, ctx: FakeRunContext
) -> None:
    result = call(ARCHIVE, ctx, save_in="folder", folder=str(work))
    assert result == ItemList.empty()
    assert not list(work.iterdir())
    assert ctx.messages(LogLevel.WARNING)


def test_bad_name_fails(work: Path, ctx: FakeRunContext) -> None:
    (work / "a.txt").write_text("a")
    with pytest.raises(ActionError):
        call(ARCHIVE, ctx, items(work / "a.txt"), name="a/b")


def test_missing_item_fails_and_leaves_no_archive(
    work: Path, ctx: FakeRunContext
) -> None:
    (work / "a.txt").write_text("a")
    with pytest.raises(ActionError, match=r"gone\.txt"):
        call(ARCHIVE, ctx, items(work / "a.txt", work / "gone.txt"))
    assert sorted(p.name for p in work.iterdir()) == ["a.txt"]


def test_stop_between_files_leaves_nothing(work: Path, ctx: FakeRunContext) -> None:
    (work / "a.txt").write_text("a")
    (work / "b.txt").write_text("b")
    polls: list[int] = []

    def stop_later() -> None:
        polls.append(1)
        if len(polls) > 2:
            ctx.stop.set()

    ctx.on_stop_poll = stop_later
    with pytest.raises(ActionError, match="stopped"):
        call(ARCHIVE, ctx, items(work / "a.txt", work / "b.txt"))
    assert sorted(p.name for p in work.iterdir()) == ["a.txt", "b.txt"]


def test_every_if_exists_choice(work: Path, ctx: FakeRunContext) -> None:
    (work / "a.txt").write_text("a")
    given = items(work / "a.txt")
    first = call(ARCHIVE, ctx, given)
    kept = call(ARCHIVE, ctx, given)
    assert kept.values == (str(work / "Archive (2).zip"),)
    assert call(ARCHIVE, ctx, given, if_exists="skip") == ItemList.empty()
    with pytest.raises(ActionError):
        call(ARCHIVE, ctx, given, if_exists="fail")
    assert call(ARCHIVE, ctx, given, if_exists="replace") == first
