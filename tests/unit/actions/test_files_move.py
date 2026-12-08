"""Move Files (spec US1)."""

import errno
import os
from pathlib import Path

import pytest

from bazzite_scheduler.actions.files import MOVE
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def files(*paths: Path) -> ItemList:
    return ItemList.of(Kind.FILE, [str(p) for p in paths])


def test_moves_on_the_same_device(work: Path, ctx: FakeRunContext) -> None:
    source = work / "a.txt"
    source.write_text("x")
    result = call(MOVE, ctx, files(source), destination=str(work / "d"))
    assert result == files(work / "d" / "a.txt")
    assert not source.exists() and (work / "d" / "a.txt").read_text() == "x"


def test_across_devices_copies_then_removes_the_source(
    work: Path, ctx: FakeRunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = work / "folder"
    (source / "in").mkdir(parents=True)
    (source / "in" / "f").write_text("f")

    real = os.rename

    def cross(*_: object) -> None:
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    def selective(src: object, dst: object) -> None:
        if ".bs-part-" in str(src):
            real(src, dst)  # type: ignore[arg-type]
        else:
            cross()

    monkeypatch.setattr(os, "rename", selective)
    call(MOVE, ctx, files(source), destination=str(work / "d"))
    assert (work / "d" / "folder" / "in" / "f").read_text() == "f"
    assert not source.exists()


def test_the_source_stays_when_the_copy_fails(
    work: Path, ctx: FakeRunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = work / "a.txt"
    source.write_text("x")
    real = os.rename

    def cross(src: object, dst: object) -> None:
        if ".bs-part-" in str(src):
            real(src, dst)  # type: ignore[arg-type]
            return
        raise OSError(errno.EXDEV, "cross")

    monkeypatch.setattr(os, "rename", cross)
    ctx.on_stop_poll = ctx.stop.set
    with pytest.raises(ActionError, match="stopped"):
        call(MOVE, ctx, files(source), destination=str(work / "d"))
    assert source.read_text() == "x"
    assert list((work / "d").iterdir()) == []


def test_clash_choices_and_replace_is_restorable(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    dest = work / "d"
    dest.mkdir()
    (dest / "a.txt").write_text("old")
    first = work / "a.txt"
    first.write_text("new1")
    assert call(MOVE, ctx, files(first), destination=str(dest)) == files(
        dest / "a (2).txt"
    )
    second = work / "a.txt"
    second.write_text("new2")
    assert (
        call(MOVE, ctx, files(second), destination=str(dest), if_exists="skip").values
        == ()
    )
    assert second.exists()
    with pytest.raises(ActionError, match="already exists"):
        call(MOVE, ctx, files(second), destination=str(dest), if_exists="fail")
    call(MOVE, ctx, files(second), destination=str(dest), if_exists="replace")
    assert (dest / "a.txt").read_text() == "new2"
    assert (trash_home / "files" / "a.txt").read_text() == "old"


def test_into_itself_and_missing_source(work: Path, ctx: FakeRunContext) -> None:
    folder = work / "src"
    (folder / "inner").mkdir(parents=True)
    with pytest.raises(ActionError, match="cannot be copied into itself"):
        call(MOVE, ctx, files(folder), destination=str(folder / "inner"))
    with pytest.raises(ActionError, match="does not exist"):
        call(MOVE, ctx, files(work / "gone"), destination=str(work / "d"))
