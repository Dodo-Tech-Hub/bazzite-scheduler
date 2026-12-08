"""Quickstart A2: back up saves (spec 002 US1)."""

import os
import zipfile
from pathlib import Path

from tests.integration.support import install_fixture_for_home, run_cli

BACKUP = "c3d4e5f6-0002-4000-8000-000000000001"
MISSING = "c3d4e5f6-0002-4000-8000-000000000002"


def test_two_runs_make_two_archives_and_a_missing_folder_fails() -> None:
    home = Path(os.environ["HOME"])
    saves = home / "Saves"
    (saves / "sub").mkdir(parents=True)
    for name in ("a.sav", "b.sav", "sub/c.sav"):
        (saves / name).write_text(name)
    install_fixture_for_home("us1-backup.json", "002")

    first = run_cli("run", BACKUP)
    assert first.returncode == 0, first.stderr
    archive = home / "Backup" / "saves.zip"
    assert archive.is_file()
    contents = archive.read_bytes()
    with zipfile.ZipFile(archive) as opened:
        assert len([n for n in opened.namelist() if n.endswith(".sav")]) == 3

    second = run_cli("run", BACKUP)
    assert second.returncode == 0, second.stderr
    assert (home / "Backup" / "saves (2).zip").is_file()
    assert archive.read_bytes() == contents

    install_fixture_for_home("us1-missing.json", "002")
    missing = run_cli("run", MISSING)
    assert missing.returncode == 1
    assert str(home / "NoSuchFolder") in missing.stderr
