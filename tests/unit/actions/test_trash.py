"""The freedesktop trash rules (research A2, FR-010)."""

import os
import re
import stat
from pathlib import Path
from urllib.parse import unquote

import pytest

from bazzite_scheduler.actions import trash
from bazzite_scheduler.engine.contract import ActionError


@pytest.fixture
def home_trash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "hostdata"
    monkeypatch.setenv("HOST_XDG_DATA_HOME", str(data))
    return data / "Trash"


def make_file(folder: Path, name: str = "a.txt", text: str = "x") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(text)
    return path


def info_of(trash_folder: Path, name: str) -> dict[str, str]:
    text = (trash_folder / "info" / f"{name}.trashinfo").read_text()
    lines = text.splitlines()
    assert lines[0] == "[Trash Info]"
    return dict(line.split("=", 1) for line in lines[1:] if "=" in line)


def test_home_trash_comes_from_the_host_data_folder(home_trash: Path) -> None:
    assert trash.home_trash_dir() == home_trash


def test_home_trash_falls_back_to_xdg_then_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("HOST_XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    assert trash.home_trash_dir() == Path(os.environ["XDG_DATA_HOME"]) / "Trash"
    monkeypatch.delenv("XDG_DATA_HOME")
    assert trash.home_trash_dir() == Path.home() / ".local/share/Trash"


def test_a_file_goes_to_the_home_trash_with_an_info_file(home_trash: Path) -> None:
    path = make_file(Path.home() / "Downloads", "old file.txt", "data")
    moved = trash.move_to_trash(path)
    assert not path.exists()
    assert moved == home_trash / "files" / "old file.txt"
    assert moved.read_text() == "data"
    info = info_of(home_trash, "old file.txt")
    assert unquote(info["Path"]) == str(path)
    assert info["Path"] == str(path).replace(" ", "%20")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", info["DeletionDate"])


def test_a_folder_is_trashed_whole(home_trash: Path) -> None:
    folder = Path.home() / "stuff"
    make_file(folder / "inner", "f.txt")
    moved = trash.move_to_trash(folder)
    assert (moved / "inner" / "f.txt").read_text() == "x"
    assert not folder.exists()


def test_a_link_is_trashed_not_its_target(home_trash: Path) -> None:
    target = make_file(Path.home() / "t", "target.txt")
    link = Path.home() / "link"
    link.symlink_to(target)
    trash.move_to_trash(link)
    assert target.exists() and not link.is_symlink()
    assert (home_trash / "files" / "link").is_symlink()


def test_a_name_clash_adds_a_number_to_the_trash_name(home_trash: Path) -> None:
    first = make_file(Path.home() / "one", "same.txt", "1")
    second = make_file(Path.home() / "two", "same.txt", "2")
    third = make_file(Path.home() / "three", "same.txt", "3")
    trash.move_to_trash(first)
    trash.move_to_trash(second)
    trash.move_to_trash(third)
    names = sorted(p.name for p in (home_trash / "files").iterdir())
    assert names == ["same.txt", "same.txt.2", "same.txt.3"]
    assert info_of(home_trash, "same.txt.2")["Path"] == str(second)
    assert (home_trash / "files" / "same.txt.3").read_text() == "3"


def test_trash_folders_are_private(home_trash: Path) -> None:
    trash.move_to_trash(make_file(Path.home() / "x"))
    for folder in (home_trash, home_trash / "files", home_trash / "info"):
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700


def test_a_failed_rename_removes_the_info_file_and_keeps_the_item(
    home_trash: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = make_file(Path.home() / "x", "keep.txt")

    def broken(*_: object) -> None:
        raise OSError("cross-device")

    monkeypatch.setattr(os, "rename", broken)
    with pytest.raises(ActionError, match="cannot be moved to the trash on this drive"):
        trash.move_to_trash(path)
    monkeypatch.undo()
    assert path.read_text() == "x"
    assert list((home_trash / "info").iterdir()) == []


def test_it_never_deletes_when_the_trash_is_unusable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "hostdata"
    blocker.write_text("a file where the folder should be")
    monkeypatch.setenv("HOST_XDG_DATA_HOME", str(blocker))
    path = make_file(Path.home() / "x", "keep.txt")
    with pytest.raises(ActionError, match="not deleted"):
        trash.move_to_trash(path)
    assert path.exists()


def test_a_missing_item_is_an_error(home_trash: Path) -> None:
    with pytest.raises(ActionError, match="does not exist"):
        trash.move_to_trash(Path.home() / "nope")


# Top-folder trash on another device


def test_top_trash_uses_the_sticky_shared_folder_when_it_is_valid(
    tmp_path: Path,
) -> None:
    top = tmp_path / "disk"
    shared = top / ".Trash"
    shared.mkdir(parents=True)
    shared.chmod(0o1777)
    found = trash.top_trash_dir(top, 1000)
    assert found == shared / "1000"
    assert stat.S_IMODE(found.stat().st_mode) == 0o700


def test_top_trash_falls_back_to_a_private_folder(tmp_path: Path) -> None:
    top = tmp_path / "disk"
    top.mkdir()
    (top / ".Trash").mkdir()  # not sticky
    found = trash.top_trash_dir(top, 1000)
    assert found == top / ".Trash-1000"
    assert stat.S_IMODE(found.stat().st_mode) == 0o700


def test_top_trash_refuses_a_symlinked_shared_folder(tmp_path: Path) -> None:
    top = tmp_path / "disk"
    top.mkdir()
    real = tmp_path / "elsewhere"
    real.mkdir()
    real.chmod(0o1777)
    (top / ".Trash").symlink_to(real)
    assert trash.top_trash_dir(top, 1000) == top / ".Trash-1000"


def test_top_trash_none_when_nothing_can_be_made(tmp_path: Path) -> None:
    top = tmp_path / "gone"
    assert trash.top_trash_dir(top, 1000) is None


def test_an_item_on_another_device_uses_a_relative_path_in_the_top_trash(
    home_trash: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    top = tmp_path / "disk"
    path = make_file(top / "sub", "far.txt")
    monkeypatch.setattr(trash, "same_device", lambda a, b: False)
    monkeypatch.setattr(trash, "mount_point", lambda p: top)
    moved = trash.move_to_trash(path)
    folder = top / f".Trash-{os.getuid()}"
    assert moved == folder / "files" / "far.txt"
    assert info_of(folder, "far.txt")["Path"] == "sub/far.txt"
    assert not (home_trash / "files").exists() or not list(
        (home_trash / "files").iterdir()
    )


def test_no_top_trash_means_a_clear_failure(
    home_trash: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = make_file(tmp_path / "disk", "far.txt")
    monkeypatch.setattr(trash, "same_device", lambda a, b: False)
    monkeypatch.setattr(trash, "mount_point", lambda p: tmp_path / "no-such-mount")
    with pytest.raises(ActionError, match="not deleted"):
        trash.move_to_trash(path)
    assert path.exists()
