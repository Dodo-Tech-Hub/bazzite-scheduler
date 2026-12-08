"""Nothing is lost for good: every removal goes to the trash first (spec SC-002, FR-010)."""

import http.client
from pathlib import Path

import pytest

from bazzite_scheduler.actions.files import ARCHIVE, COPY, MOVE, TRASH
from bazzite_scheduler.actions.internet import DOWNLOAD
from bazzite_scheduler.actions.text import NEW_FILE
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call
from tests.unit.actions.test_internet_download import FakeConnection, FakeResponse


def trashed(trash_home: Path) -> dict[str, bytes]:
    folder = trash_home / "files"
    return {p.name: p.read_bytes() for p in folder.iterdir()} if folder.exists() else {}


def test_move_to_trash_is_restorable(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    (work / "a").write_bytes(b"keep me")
    call(TRASH, ctx, ItemList.of(Kind.FILE, [str(work / "a")]))
    assert trashed(trash_home) == {"a": b"keep me"}
    assert f"Path={work / 'a'}" in (trash_home / "info" / "a.trashinfo").read_text()


def test_copy_replace_trashes_the_old_item(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    (work / "in").mkdir()
    (work / "in" / "f").write_bytes(b"new")
    (work / "out").mkdir()
    (work / "out" / "f").write_bytes(b"old")
    call(
        COPY,
        ctx,
        ItemList.of(Kind.FILE, [str(work / "in" / "f")]),
        destination=str(work / "out"),
        if_exists="replace",
    )
    assert (work / "out" / "f").read_bytes() == b"new" and trashed(trash_home) == {
        "f": b"old"
    }


def test_move_replace_trashes_the_old_item(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    (work / "in").mkdir()
    (work / "in" / "f").write_bytes(b"new")
    (work / "out").mkdir()
    (work / "out" / "f").write_bytes(b"old")
    call(
        MOVE,
        ctx,
        ItemList.of(Kind.FILE, [str(work / "in" / "f")]),
        destination=str(work / "out"),
        if_exists="replace",
    )
    assert (work / "out" / "f").read_bytes() == b"new" and trashed(trash_home) == {
        "f": b"old"
    }


def test_archive_replace_trashes_the_old_archive(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    (work / "a.txt").write_text("a")
    (work / "Archive.zip").write_bytes(b"old zip")
    call(
        ARCHIVE, ctx, ItemList.of(Kind.FILE, [str(work / "a.txt")]), if_exists="replace"
    )
    assert trashed(trash_home) == {"Archive.zip": b"old zip"}


def test_new_text_file_replace_trashes_the_old_file(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    (work / "n.txt").write_bytes(b"old")
    call(
        NEW_FILE,
        ctx,
        ItemList.of(Kind.TEXT, ["new"]),
        file_name="n.txt",
        save_in=str(work),
        if_exists="replace",
    )
    assert (work / "n.txt").read_text() == "new\n" and trashed(trash_home) == {
        "n.txt": b"old"
    }


def test_download_replace_trashes_the_old_file(
    work: Path, ctx: FakeRunContext, trash_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(http.client, "HTTPSConnection", FakeConnection)
    FakeConnection.script = lambda host, target: FakeResponse(200, b"new")
    (work / "f").write_bytes(b"old")
    call(
        DOWNLOAD,
        ctx,
        ItemList.of(Kind.URL, ["https://x.example/f"]),
        save_in=str(work),
        if_exists="replace",
    )
    assert (work / "f").read_bytes() == b"new" and trashed(trash_home) == {"f": b"old"}


def test_a_failed_replace_leaves_the_old_item_in_place(
    work: Path, ctx: FakeRunContext, trash_home: Path
) -> None:
    (work / "out").mkdir()
    (work / "out" / "f").write_bytes(b"old")
    with pytest.raises(Exception, match="does not exist"):
        call(
            COPY,
            ctx,
            ItemList.of(Kind.FILE, [str(work / "missing")]),
            destination=str(work / "out"),
            if_exists="replace",
        )
    assert (work / "out" / "f").read_bytes() == b"old" and trashed(trash_home) == {}
