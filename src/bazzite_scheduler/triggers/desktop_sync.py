"""Reconcile generated entries in the three desktop integration folders."""

import errno
import os
import stat
from collections.abc import Sequence
from pathlib import Path

from bazzite_scheduler.engine.model import is_uuid
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.owned_files import MAX_READ, owner_of
from bazzite_scheduler.triggers import SyncProblem, SyncReport
from bazzite_scheduler.triggers.desktop_entries import Entry, EntryFolders, Place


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


def reconcile_entries(entries: Sequence[Entry], folders: EntryFolders) -> SyncReport:
    """Apply rendered entries and remove stale entries using the ownership marker."""
    roots = {
        Place.DOLPHIN: folders.dolphin,
        Place.FILES: folders.files,
        Place.LAUNCHER: folders.launcher,
    }
    changes: list[str] = []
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
                if owner_of(path) != entry.workflow_id:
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
        except OSError as error:
            problems.append(
                SyncProblem(entry.workflow_id, entry.place, _file_problem(error))
            )
    return SyncReport(tuple(changes), tuple(problems))
