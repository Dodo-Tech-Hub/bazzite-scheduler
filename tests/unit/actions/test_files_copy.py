"""Copy Files (spec US1)."""

import os
from pathlib import Path

import pytest

from bazzite_scheduler.actions.files import COPY
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def files(*paths: Path) -> ItemList:
    return ItemList.of(Kind.FILE, [str(p) for p in paths])


def test_copies_a_file_keeping_its_date_and_creates_the_destination(
    work: Path, ctx: FakeRunContext
) -> None:
    source = work / "a.txt"
    source.write_text("hello")
    os.utime(source, (1_000_000_000, 1_000_000_000))
    result = call(COPY, ctx, files(source), destination=str(work / "new" / "dest"))
    copy = work / "new" / "dest" / "a.txt"
    assert result == files(copy)
    assert copy.read_text() == "hello" and source.exists()
    assert int(copy.stat().st_mtime) == 1_000_000_000


def test_copies_a_folder_with_links_as_links(work: Path, ctx: FakeRunContext) -> None:
    folder = work / "src"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "f").write_text("f")
    (folder / "link").symlink_to("sub/f")
    call(COPY, ctx, files(folder), destination=str(work / "dest"))
    assert (work / "dest" / "src" / "sub" / "f").read_text() == "f"
    assert (work / "dest" / "src" / "link").is_symlink()


def test_if_exists_choices(work: Path, ctx: FakeRunContext, trash_home: Path) -> None:
    source = work / "a.txt"
    source.write_text("new")
    dest = work / "dest"
    dest.mkdir()
    (dest / "a.txt").write_text("old")
    both = call(COPY, ctx, files(source), destination=str(dest))
    assert both == files(dest / "a (2).txt") and (dest / "a.txt").read_text() == "old"
    skipped = call(COPY, ctx, files(source), destination=str(dest), if_exists="skip")
    assert skipped.values == ()
    with pytest.raises(ActionError, match="already exists"):
        call(COPY, ctx, files(source), destination=str(dest), if_exists="fail")
    call(COPY, ctx, files(source), destination=str(dest), if_exists="replace")
    assert (dest / "a.txt").read_text() == "new"
    assert (trash_home / "files" / "a.txt").read_text() == "old"  # restorable (SC-002)


def test_copy_into_itself_fails_before_copying(work: Path, ctx: FakeRunContext) -> None:
    folder = work / "src"
    (folder / "inner").mkdir(parents=True)
    (folder / "f").write_text("f")
    for destination in (folder, folder / "inner"):
        with pytest.raises(
            ActionError, match=f'"{folder}" cannot be copied into itself.'
        ):
            call(COPY, ctx, files(folder), destination=str(destination))
    assert sorted(p.name for p in folder.iterdir()) == ["f", "inner"]


def test_a_missing_source_fails(work: Path, ctx: FakeRunContext) -> None:
    with pytest.raises(ActionError, match="does not exist"):
        call(COPY, ctx, files(work / "gone"), destination=str(work / "d"))


def test_a_failure_removes_the_partial_copy(
    work: Path, ctx: FakeRunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = work / "a.txt"
    source.write_text("x")

    def full_disk(*_: object, **__: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("shutil.copystat", full_disk)
    with pytest.raises(ActionError, match="No space left on device"):
        call(COPY, ctx, files(source), destination=str(work / "d"))
    assert list((work / "d").iterdir()) == []


def test_stop_leaves_no_partial_item(work: Path, ctx: FakeRunContext) -> None:
    source = work / "big.bin"
    source.write_bytes(b"x" * (3 * 1024 * 1024))
    ctx.on_stop_poll = ctx.stop.set
    with pytest.raises(ActionError, match="stopped"):
        call(COPY, ctx, files(source), destination=str(work / "d"))
    assert list((work / "d").iterdir()) == []
