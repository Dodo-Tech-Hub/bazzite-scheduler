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


def test_registered_sync_uses_all_workflows_and_updates_launcher_cache(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bazzite_scheduler import triggers
    from bazzite_scheduler.engine.model import WorkflowType
    from bazzite_scheduler.host import bridge
    from bazzite_scheduler.triggers import unit_sync

    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    monkeypatch.setattr(EntryFolders, "defaults", lambda: folders)
    monkeypatch.setattr(desktop_sync, "data_home", lambda: tmp_path / "private")
    first, second = [make_workflow(type=WorkflowType.APPLICATION) for _ in range(2)]
    scheduler_problem = SyncProblem(first.id, "Timer", "Timer failed.")
    monkeypatch.setattr(
        unit_sync,
        "sync",
        lambda *_, **__: triggers.SyncReport(problems=(scheduler_problem,)),
    )
    calls: list[bridge.HostCommand] = []

    def host_run(command: bridge.HostCommand) -> bridge.HostResult:
        calls.append(command)
        return bridge.HostResult(0, "", "")

    monkeypatch.setattr(bridge, "run", host_run)
    assert triggers.sync_all([first, second], only=first.id) == [scheduler_problem]
    assert len(list(folders.launcher.glob("*.desktop"))) == 2
    assert [(cmd.program, tuple(cmd.args)) for cmd in calls] == [
        ("update-desktop-database", ("-q", str(folders.launcher)))
    ]
    assert triggers.sync_all([first, second], only=first.id) == [scheduler_problem]
    assert len(calls) == 1
    assert triggers.sync_all([]) == [scheduler_problem]
    assert list(folders.launcher.glob("*.desktop")) == []
    assert len(calls) == 2


def test_owned_script_name_can_be_reassigned_when_a_duplicate_is_deleted(
    entry_setup: tuple[Entry, EntryFolders],
) -> None:
    entry, folders = entry_setup
    next_id = make_workflow().id
    second = replace(
        entry,
        path=entry.path.with_name(f"{entry.path.name} (2)"),
        workflow_id=next_id,
        content=entry.content.replace(entry.workflow_id, next_id),
    )
    assert not reconcile_entries([entry, second], folders).problems
    survivor = replace(second, path=entry.path)
    assert not reconcile_entries([survivor], folders).problems
    assert entry.path.read_text() == survivor.content
    assert not second.path.exists()


def test_sync_repairs_missing_entries_and_tracks_workflow_edits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bazzite_scheduler.engine.model import TriggerSettings, WorkflowType
    from bazzite_scheduler.host import bridge

    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    monkeypatch.setattr(EntryFolders, "defaults", lambda: folders)
    monkeypatch.setattr(desktop_sync, "data_home", lambda: tmp_path / "data")
    monkeypatch.setattr(bridge, "run", lambda _command: bridge.HostResult(0, "", ""))
    workflow = make_workflow(type=WorkflowType.QUICK_ACTION, name="Resize")
    assert not desktop_sync.sync([workflow]).problems
    dolphin = folders.dolphin / f"bazzite-scheduler-{workflow.id}.desktop"
    script = folders.files / workflow.name
    assert dolphin.exists() and script.exists()

    script.unlink()
    stray_name = make_workflow().id
    (folders.files / "Stray").write_text(f"#!/bin/sh\n{marker_line(stray_name)}\n")
    foreign = folders.files / "Keep"
    foreign.write_text("foreign")
    assert not desktop_sync.sync([workflow]).problems
    assert script.exists()
    assert not (folders.files / "Stray").exists()
    assert foreign.read_text() == "foreign"

    renamed = replace(
        workflow,
        name="Crop Photos",
        trigger=TriggerSettings(
            desktop={
                "kind": "images",
                "file_managers": "dolphin",
                "icon": "",
                "show_progress_window": False,
            }
        ),
    )
    assert not desktop_sync.sync([renamed]).problems
    assert not script.exists()
    assert "MimeType=image/*;" in dolphin.read_text()
    assert "Name=Crop Photos" in dolphin.read_text()

    application = replace(
        renamed, type=WorkflowType.APPLICATION, trigger=TriggerSettings()
    )
    assert not desktop_sync.sync([application]).problems
    launcher = folders.launcher / dolphin.name
    assert launcher.exists() and not dolphin.exists()
    assert not desktop_sync.sync(
        [replace(application, type=WorkflowType.MANUAL)]
    ).problems
    assert not launcher.exists()
    assert foreign.read_text() == "foreign"


def test_sync_refuses_an_entry_folder_with_a_symlinked_parent(tmp_path: Path) -> None:
    external = tmp_path / "elsewhere"
    external.mkdir()
    parent = tmp_path / "nautilus"
    parent.symlink_to(external, target_is_directory=True)
    folders = EntryFolders(tmp_path / "dolphin", parent / "scripts", tmp_path / "apps")
    workflow_id = make_workflow().id
    entry = Entry(
        Place.FILES,
        workflow_id,
        folders.files / "Resize",
        0o700,
        f"#!/bin/sh\n{marker_line(workflow_id)}\n",
        "Resize",
    )
    report = reconcile_entries([entry], folders)
    assert not report.changes
    assert report.problems == (
        SyncProblem(None, Place.FILES, "There is a link where the entry should go."),
    )
    assert list(external.iterdir()) == []
