"""Get Folder Contents (spec US2)."""

from pathlib import Path

import pytest

from bazzite_scheduler.actions.files import GET_FOLDER_CONTENTS
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from tests.unit.actions.conftest import FakeRunContext, call


def given(*paths: Path) -> ItemList:
    return ItemList.of(Kind.FILE, [str(p) for p in paths])


def test_lists_in_name_order_without_hidden_items(
    work: Path, ctx: FakeRunContext
) -> None:
    for name in ("b.txt", "A.txt", ".hidden", "c"):
        (work / name).write_text("")
    result = call(GET_FOLDER_CONTENTS, ctx, given(work))
    assert [Path(v).name for v in result.values] == ["A.txt", "b.txt", "c"]


def test_hidden_items_on_request(work: Path, ctx: FakeRunContext) -> None:
    (work / ".hidden").write_text("")
    result = call(GET_FOLDER_CONTENTS, ctx, given(work), hidden=True)
    assert [Path(v).name for v in result.values] == [".hidden"]


def test_subfolders_do_not_follow_links_or_enter_hidden_folders(
    work: Path, ctx: FakeRunContext, tmp_path: Path
) -> None:
    (work / "sub").mkdir()
    (work / "sub" / "in.txt").write_text("")
    (work / ".h").mkdir()
    (work / ".h" / "secret").write_text("")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "far.txt").write_text("")
    (work / "link").symlink_to(outside)
    result = call(GET_FOLDER_CONTENTS, ctx, given(work), subfolders=True)
    names = [str(Path(v).relative_to(work)) for v in result.values]
    assert "sub/in.txt" in names and "sub" in names and "link" in names
    assert not any("secret" in n or "far.txt" in n or n == ".h" for n in names)


def test_a_file_input_is_skipped_with_a_warning(
    work: Path, ctx: FakeRunContext
) -> None:
    (work / "f").write_text("")
    assert call(GET_FOLDER_CONTENTS, ctx, given(work / "f")).values == ()
    assert ctx.messages(LogLevel.WARNING)


def test_missing_folder_fails(work: Path, ctx: FakeRunContext) -> None:
    with pytest.raises(ActionError, match="nope"):
        call(GET_FOLDER_CONTENTS, ctx, given(work / "nope"))


def test_unreadable_folder_fails(work: Path, ctx: FakeRunContext) -> None:
    locked = work / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        if Path(locked).stat().st_mode & 0o777 == 0 and __import__("os").access(
            locked, 4
        ):
            pytest.skip("running as a user that ignores permissions")
        with pytest.raises(ActionError):
            call(GET_FOLDER_CONTENTS, ctx, given(locked))
    finally:
        locked.chmod(0o700)


def test_empty_folder_gives_an_empty_list(work: Path, ctx: FakeRunContext) -> None:
    assert call(GET_FOLDER_CONTENTS, ctx, given(work)).values == ()
