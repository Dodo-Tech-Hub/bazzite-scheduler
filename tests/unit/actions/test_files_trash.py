"""Move to Trash (spec US2)."""

import os
from pathlib import Path

import pytest

from bazzite_scheduler.actions import trash
from bazzite_scheduler.actions.files import TRASH
from bazzite_scheduler.engine.contract import ActionError, CheckInput, PathOperation
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from tests.unit.actions.conftest import FakeRunContext, call


def given(*paths: Path) -> ItemList:
    return ItemList.of(Kind.FILE, [str(p) for p in paths])


def test_goes_to_the_trash_and_is_restorable(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    path = work / "old.txt"
    path.write_text("x")
    assert call(TRASH, ctx, given(path)).values == ()
    assert not path.exists()
    assert (trash_home / "files" / "old.txt").read_text() == "x"
    info = (trash_home / "info" / "old.txt.trashinfo").read_text()
    assert f"Path={path}" in info and "DeletionDate=" in info


def test_an_already_gone_item_is_skipped_with_a_warning(
    work: Path, ctx: FakeRunContext
) -> None:
    call(TRASH, ctx, given(work / "gone"))
    assert ctx.messages(LogLevel.WARNING)


def test_an_unusable_trash_fails_and_keeps_the_file(
    work: Path, ctx: FakeRunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = work / "keep.txt"
    path.write_text("x")

    def broken(_: Path) -> Path:
        raise ActionError(
            f'"{path}" cannot be moved to the trash on this drive, so it was not deleted.'
        )

    monkeypatch.setattr(trash, "move_to_trash", broken)
    with pytest.raises(ActionError, match="so it was not deleted"):
        call(TRASH, ctx, given(path))
    assert path.exists()


def test_an_empty_list_succeeds(ctx: FakeRunContext) -> None:
    assert call(TRASH, ctx).values == ()


def test_permanently_deletes_files_and_folders(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    (work / "d").mkdir()
    (work / "d" / "f").write_text("")
    (work / "g").write_text("")
    call(TRASH, ctx, given(work / "d", work / "g"), permanently=True)
    assert not (work / "d").exists() and not (work / "g").exists()
    assert not trash_home.exists()


def test_the_check_warns_without_blocking() -> None:
    assert TRASH.check is not None
    assert TRASH.check(CheckInput({"permanently": False}, None, 0)) == []  # type: ignore[arg-type]
    [problem] = TRASH.check(CheckInput({"permanently": True}, None, 0))  # type: ignore[arg-type]
    assert not problem.blocks_run
    assert problem.message == "Files will be deleted for good and cannot be restored."


def test_the_touch_depends_on_permanently() -> None:
    touch = TRASH.input_touch
    assert touch is not None
    assert touch.operation is PathOperation.MOVE_TO_TRASH
    assert touch.when == ("permanently", True, PathOperation.DELETE_PERMANENTLY)
    assert os.name == "posix"
