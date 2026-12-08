"""Quickstart A3: clean up old downloads (spec 002 US2)."""

import os
import time
from pathlib import Path

from tests.integration.support import install_fixture_for_home, run_cli

CLEANUP = "c3d4e5f6-0002-4000-8000-000000000005"


def age(path: Path, days: int) -> None:
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))


def test_old_files_go_to_the_trash_and_a_second_run_succeeds() -> None:
    home = Path(os.environ["HOME"])
    folder = home / "Downloads"
    folder.mkdir()
    for name, days in (("old1.txt", 40), ("old2.txt", 40), ("new.txt", 10)):
        (folder / name).write_text(name)
        age(folder / name, days)
    install_fixture_for_home("us2-cleanup.json", "002")

    first = run_cli("run", CLEANUP)
    assert first.returncode == 0, first.stderr
    trash = Path(os.environ["XDG_DATA_HOME"]) / "Trash"
    assert sorted(p.name for p in (trash / "files").iterdir()) == [
        "old1.txt",
        "old2.txt",
    ]
    for name in ("old1.txt", "old2.txt"):
        info = (trash / "info" / f"{name}.trashinfo").read_text()
        assert f"Path={folder / name}" in info
    assert [p.name for p in folder.iterdir()] == ["new.txt"]

    second = run_cli("run", CLEANUP)
    assert second.returncode == 0, second.stderr
    assert [p.name for p in folder.iterdir()] == ["new.txt"]
