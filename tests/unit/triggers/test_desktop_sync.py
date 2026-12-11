import errno
from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.storage.owned_files import marker_line
from bazzite_scheduler.triggers import SyncProblem, desktop_sync
from bazzite_scheduler.triggers.desktop_entries import Entry, EntryFolders, Place
from bazzite_scheduler.triggers.desktop_sync import reconcile_entries
from tests.unit.builders import make_workflow


@pytest.fixture
def entry_setup(tmp_path: Path) -> tuple[Entry, EntryFolders]:
    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    workflow_id = make_workflow().id
    entry = Entry(
        Place.FILES,
        workflow_id,
        folders.files / "Resize Photos",
        0o700,
        f"#!/bin/sh\n{marker_line(workflow_id)}\n",
        "Resize Photos",
    )
    return entry, folders


def test_reconcile_owned_entry_and_mode(
    entry_setup: tuple[Entry, EntryFolders],
) -> None:
    entry, folders = entry_setup
    assert reconcile_entries([entry], folders).changes
    foreign = entry.path.parent / "Other"
    foreign.write_text("keep")
    unchanged = entry.path.stat()
    assert not reconcile_entries([entry], folders).changes
    assert entry.path.stat().st_ino == unchanged.st_ino
    entry.path.chmod(0o600)
    assert reconcile_entries([entry], folders).changes
    assert entry.path.stat().st_mode & 0o777 == entry.mode
    changed = replace(entry, content=entry.content + "# edit\n")
    assert reconcile_entries([changed], folders).changes
    assert entry.path.read_text() == changed.content
    assert reconcile_entries([], folders).changes
    assert not entry.path.exists()
    assert foreign.read_text() == "keep"


def test_foreign_files_links_and_outside_paths_are_preserved(
    entry_setup: tuple[Entry, EntryFolders], tmp_path: Path
) -> None:
    entry, folders = entry_setup
    folders.files.mkdir()
    target = tmp_path / "other"
    target.write_text(entry.content)
    entry.path.write_text("foreign")
    assert reconcile_entries([entry], folders).problems
    assert entry.path.read_text() == "foreign"
    entry.path.unlink()
    entry.path.symlink_to(target)
    assert reconcile_entries([entry], folders).problems
    assert reconcile_entries([replace(entry, path=target)], folders).problems
    reconcile_entries([], folders)
    assert entry.path.is_symlink()
    assert target.read_text() == entry.content


@pytest.mark.parametrize(
    ("code", "message"),
    [
        (errno.EROFS, "The desktop folder is not writable."),
        (errno.ENOSPC, "The disk is full."),
    ],
)
def test_write_errors_report_the_workflow_and_place(
    entry_setup: tuple[Entry, EntryFolders],
    monkeypatch: pytest.MonkeyPatch,
    code: int,
    message: str,
) -> None:
    entry, folders = entry_setup

    def fail(*args: object, **kwargs: object) -> None:
        raise OSError(code, message)

    monkeypatch.setattr(desktop_sync, "write_atomic", fail)
    report = reconcile_entries([entry], folders)
    assert not report.changes
    assert report.problems == (SyncProblem(entry.workflow_id, entry.place, message),)
