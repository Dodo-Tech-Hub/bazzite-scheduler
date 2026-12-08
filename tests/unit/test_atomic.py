import os
import stat
from pathlib import Path

import pytest

from bazzite_scheduler.storage import atomic


def mode_of(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_write_creates_a_private_file(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    atomic.write_atomic(target, b"hello")
    assert target.read_bytes() == b"hello"
    assert mode_of(target) == 0o600


def test_write_mode_override(tmp_path: Path) -> None:
    target = tmp_path / "run.sh"
    atomic.write_atomic(target, b"x", mode=0o700)
    assert mode_of(target) == 0o700


def test_write_replaces_completely(tmp_path: Path) -> None:
    work = tmp_path / "work"
    target = work / "a.json"
    atomic.write_atomic(target, b"long old content")
    atomic.write_atomic(target, b"new")
    assert target.read_bytes() == b"new"
    assert [p.name for p in work.iterdir()] == ["a.json"]


def test_failure_before_replace_keeps_old_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    work = tmp_path / "work"
    target = work / "a.json"
    atomic.write_atomic(target, b"old")

    def boom(src: object, dst: object) -> None:
        raise OSError("disk went away")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk went away"):
        atomic.write_atomic(target, b"new")
    monkeypatch.undo()
    assert target.read_bytes() == b"old"
    assert [p.name for p in work.iterdir()] == ["a.json"]


def test_write_creates_missing_folders_privately(tmp_path: Path) -> None:
    target = tmp_path / "x" / "y" / "a.json"
    atomic.write_atomic(target, b"1")
    assert mode_of(target.parent) == 0o700
    assert mode_of(target.parent.parent) == 0o700


def test_make_dir_mode_and_idempotence(tmp_path: Path) -> None:
    folder = tmp_path / "a" / "b" / "c"
    atomic.make_dir(folder)
    atomic.make_dir(folder)
    for part in (folder, folder.parent, folder.parent.parent):
        assert mode_of(part) == 0o700
