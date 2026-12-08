"""The "If the name exists" rule, the new-name rule, and partial outputs (research A3)."""

import re
from pathlib import Path

import pytest

from bazzite_scheduler.actions import clash, trash
from bazzite_scheduler.engine.contract import ActionError
from tests.unit.actions.conftest import FakeRunContext


@pytest.fixture(autouse=True)
def home_trash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOST_XDG_DATA_HOME", str(tmp_path / "hostdata"))
    return tmp_path / "hostdata" / "Trash"


def test_new_names_must_be_plain_file_names() -> None:
    assert clash.validate_name("report.txt", "/x/a") == "report.txt"
    assert clash.validate_name("é" * 127, "/x/a")  # 254 bytes
    for bad in ("", "a/b", "nul\0byte", "é" * 128, "x" * 256):
        with pytest.raises(
            ActionError, match=r'The new name for "/x/a" is not allowed\.'
        ):
            clash.validate_name(bad, "/x/a")


def test_free_name_numbers_files_and_folders(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("1")
    assert clash.free_name(tmp_path, "b.txt") == "b.txt"
    assert clash.free_name(tmp_path, "a.txt") == "a (2).txt"
    (tmp_path / "a (2).txt").write_text("2")
    assert clash.free_name(tmp_path, "a.txt") == "a (3).txt"
    (tmp_path / "stuff").mkdir()
    assert clash.free_name(tmp_path, "stuff", folder_item=True) == "stuff (2)"
    assert clash.free_name(tmp_path, ".hidden") == ".hidden"


def test_decide_keep_both_picks_a_free_name(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("old")
    target = clash.decide(tmp_path, "a.txt", "keep_both")
    assert target is not None and target.path == tmp_path / "a (2).txt"


def test_decide_without_a_clash_uses_the_name_for_every_choice(tmp_path: Path) -> None:
    for choice in ("keep_both", "replace", "skip", "fail", "append"):
        target = clash.decide(tmp_path, "new.txt", choice)
        assert target is not None and target.path == tmp_path / "new.txt"
        assert not target.trash_existing and not target.append


def test_decide_skip_and_fail(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("old")
    assert clash.decide(tmp_path, "a.txt", "skip") is None
    with pytest.raises(
        ActionError, match=re.escape(f'"{tmp_path / "a.txt"}" already exists.')
    ):
        clash.decide(tmp_path, "a.txt", "fail")


def test_decide_replace_and_append_flag_the_target(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("old")
    replace = clash.decide(tmp_path, "a.txt", "replace")
    assert replace is not None and replace.trash_existing
    append = clash.decide(tmp_path, "a.txt", "append")
    assert append is not None and append.append and append.path == tmp_path / "a.txt"


def test_partial_output_is_hidden_then_renamed(tmp_path: Path) -> None:
    target = clash.decide(tmp_path, "out.bin", "keep_both")
    assert target is not None
    with clash.Partial(target) as part:
        assert re.fullmatch(r"\.out\.bin\.bs-part-[0-9a-f]{8}", part.path.name)
        part.path.write_text("data")
        assert not (tmp_path / "out.bin").exists()
    assert (tmp_path / "out.bin").read_text() == "data"
    assert [p.name for p in tmp_path.iterdir() if "out" in p.name] == ["out.bin"]


def test_partial_output_is_removed_on_failure(tmp_path: Path) -> None:
    target = clash.decide(tmp_path, "out.bin", "keep_both")
    assert target is not None
    with pytest.raises(RuntimeError), clash.Partial(target) as part:
        part.path.write_text("half")
        raise RuntimeError("boom")
    assert [
        p for p in tmp_path.iterdir() if "bs-part" in p.name or p.name.startswith("out")
    ] == []


def test_partial_folder_output_is_removed_on_failure(tmp_path: Path) -> None:
    target = clash.decide(tmp_path, "out", "keep_both", folder_item=True)
    assert target is not None
    with pytest.raises(RuntimeError), clash.Partial(target) as part:
        part.path.mkdir()
        (part.path / "inner").write_text("half")
        raise RuntimeError("boom")
    assert [
        p for p in tmp_path.iterdir() if "bs-part" in p.name or p.name.startswith("out")
    ] == []


def test_replace_trashes_the_old_item_only_when_the_new_one_is_complete(
    tmp_path: Path, home_trash: Path
) -> None:
    (tmp_path / "a.txt").write_text("old")
    target = clash.decide(tmp_path, "a.txt", "replace")
    assert target is not None
    with pytest.raises(RuntimeError), clash.Partial(target) as part:
        part.path.write_text("half")
        raise RuntimeError("boom")
    assert (tmp_path / "a.txt").read_text() == "old"  # untouched when the write failed
    with clash.Partial(target) as part:
        part.path.write_text("new")
    assert (tmp_path / "a.txt").read_text() == "new"
    assert (home_trash / "files" / "a.txt").read_text() == "old"  # restorable


def test_replace_fails_when_the_trash_is_unusable_and_keeps_both(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.txt").write_text("old")
    blocker = tmp_path / "blocker"
    blocker.write_text("file")
    monkeypatch.setenv("HOST_XDG_DATA_HOME", str(blocker))
    target = clash.decide(tmp_path, "a.txt", "replace")
    assert target is not None
    with pytest.raises(ActionError, match="not deleted"), clash.Partial(target) as part:
        part.path.write_text("new")
    assert (tmp_path / "a.txt").read_text() == "old"
    assert not [p for p in tmp_path.iterdir() if "bs-part" in p.name]


def test_copy_file_copies_in_chunks_with_dates(
    tmp_path: Path, ctx: FakeRunContext
) -> None:
    source = tmp_path / "src.bin"
    source.write_bytes(b"x" * (clash.CHUNK * 2 + 5))
    source.touch()
    import os

    os.utime(source, (1_000_000_000, 1_000_000_000))
    polls: list[int] = []
    ctx.on_stop_poll = lambda: polls.append(1)
    clash.copy_file(source, tmp_path / "dst.bin", ctx)
    assert (tmp_path / "dst.bin").read_bytes() == source.read_bytes()
    assert int((tmp_path / "dst.bin").stat().st_mtime) == 1_000_000_000
    assert len(polls) >= 3


def test_copy_file_stops_between_chunks(tmp_path: Path, ctx: FakeRunContext) -> None:
    source = tmp_path / "src.bin"
    source.write_bytes(b"x" * (clash.CHUNK * 3))
    ctx.on_stop_poll = ctx.stop.set
    with pytest.raises(ActionError, match="stopped"):
        clash.copy_file(source, tmp_path / "dst.bin", ctx)


def test_copy_tree_keeps_links_as_links(tmp_path: Path, ctx: FakeRunContext) -> None:
    source = tmp_path / "src"
    (source / "sub").mkdir(parents=True)
    (source / "sub" / "f.txt").write_text("f")
    (source / "link").symlink_to("sub/f.txt")
    clash.copy_tree(source, tmp_path / "dst", ctx)
    assert (tmp_path / "dst" / "sub" / "f.txt").read_text() == "f"
    assert (tmp_path / "dst" / "link").is_symlink()
    assert str((tmp_path / "dst" / "link").readlink()) == "sub/f.txt"


def test_trash_module_is_used_for_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Path] = []

    def fake(path: Path) -> Path:
        seen.append(path)
        return path

    monkeypatch.setattr(trash, "move_to_trash", fake)
    (tmp_path / "a.txt").write_text("old")
    target = clash.decide(tmp_path, "a.txt", "replace")
    assert target is not None
    with clash.Partial(target) as part:
        part.path.write_text("new")
    assert seen == [tmp_path / "a.txt"]
