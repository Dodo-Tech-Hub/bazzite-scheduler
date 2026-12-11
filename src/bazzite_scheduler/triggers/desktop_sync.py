"""Reconcile generated entries in the three desktop integration folders."""

import errno
import logging
import os
import stat
from collections.abc import Sequence
from pathlib import Path

from bazzite_scheduler.engine.model import Workflow, is_uuid
from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.owned_files import MAX_READ, owner_of
from bazzite_scheduler.storage.paths import data_home
from bazzite_scheduler.triggers import SyncProblem, SyncReport
from bazzite_scheduler.triggers.desktop_entries import (
    Entry,
    EntryFolders,
    Place,
    desired_entries,
)


def _belongs(path: Path, place: Place, owner: str) -> bool:
    return is_uuid(owner) and (
        place is Place.FILES or path.name == f"bazzite-scheduler-{owner}.desktop"
    )


def _matches(path: Path, mode: int, content: bytes) -> bool:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        current = os.fstat(stream.fileno()).st_mode
        return (
            stat.S_ISREG(current)
            and stat.S_IMODE(current) == mode
            and stream.read(MAX_READ + 1) == content
        )


def _file_problem(error: OSError) -> str:
    if error.errno == errno.ENOSPC:
        return "The disk is full."
    if error.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
        return "The desktop folder is not writable."
    if error.errno == errno.ELOOP:
        return "There is a link where the entry should go."
    return "The desktop entry could not be updated."


def reconcile_entries(
    entries: Sequence[Entry], folders: EntryFolders, *, refresh_launcher: bool = False
) -> SyncReport:
    """Apply rendered entries and remove stale entries using the ownership marker."""
    roots = {
        Place.DOLPHIN: folders.dolphin,
        Place.FILES: folders.files,
        Place.LAUNCHER: folders.launcher,
    }
    changes: list[str] = []
    launcher_changed = False
    problems: list[SyncProblem] = []
    desired: dict[Path, Entry] = {}
    blocked: set[Place] = set()
    for entry in entries:
        if entry.path.parent != roots[entry.place] or not _belongs(
            entry.path, entry.place, entry.workflow_id
        ):
            problems.append(
                SyncProblem(
                    entry.workflow_id,
                    entry.place,
                    "The entry is outside its desktop folder.",
                )
            )
            blocked.add(entry.place)
        else:
            desired[entry.path] = entry

    for place, root in roots.items():
        if place in blocked:
            continue
        try:
            if root.is_symlink():
                raise OSError(errno.ELOOP, "Desktop folder is a link")
            present = sorted(root.iterdir())
        except FileNotFoundError:
            continue
        except OSError as error:
            problems.append(SyncProblem(None, place, _file_problem(error)))
            blocked.add(place)
            continue
        for path in present:
            if path in desired:
                continue
            owner = owner_of(path)
            if owner is None or not _belongs(path, place, owner):
                continue
            try:
                path.unlink()
                changes.append(f"Removed {path.name}.")
                launcher_changed |= place is Place.LAUNCHER
            except OSError as error:
                problems.append(SyncProblem(owner, place, _file_problem(error)))

    for entry in desired.values():
        if entry.place in blocked:
            continue
        path = entry.path
        try:
            try:
                current = path.lstat()
            except FileNotFoundError:
                current = None
            if current is not None:
                if stat.S_ISLNK(current.st_mode):
                    raise OSError(errno.ELOOP, "Entry is a link")
                owner = owner_of(path)
                if owner is None or not _belongs(path, entry.place, owner):
                    problems.append(
                        SyncProblem(
                            entry.workflow_id,
                            entry.place,
                            "A file not made by Bazzite Scheduler already uses this name.",
                        )
                    )
                    continue
            content = entry.content.encode("utf-8")
            if current is not None and _matches(path, entry.mode, content):
                continue
            write_atomic(path, content, mode=entry.mode)
            changes.append(f"Updated {path.name}.")
            launcher_changed |= entry.place is Place.LAUNCHER
        except OSError as error:
            problems.append(
                SyncProblem(entry.workflow_id, entry.place, _file_problem(error))
            )
    if refresh_launcher and launcher_changed:
        _refresh_launcher(folders.launcher)
    return SyncReport(tuple(changes), tuple(problems))


def _refresh_launcher(folder: Path) -> None:
    logger = logging.getLogger(__name__)
    try:
        result = bridge.run(
            bridge.HostCommand(
                "update-desktop-database", ("-q", str(folder)), timeout=10
            )
        )
        if result.exit_status:
            logger.warning("Could not refresh the desktop launcher list.")
    except bridge.HostError as error:
        logger.warning("Could not refresh the desktop launcher list: %s", error)


def sync(workflows: Sequence[Workflow], only: str | None = None) -> SyncReport:
    """Reconcile all desktop entries together so duplicate names stay consistent."""
    folders = EntryFolders.defaults()
    entries, problems = desired_entries(workflows, folders, data_home() / "icons")
    report = reconcile_entries(entries, folders, refresh_launcher=True)
    return SyncReport(report.changes, (*problems, *report.problems))
