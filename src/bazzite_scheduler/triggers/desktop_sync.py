"""Reconcile generated entries in the three desktop integration folders."""

import errno
import logging
import os
import stat
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree

from bazzite_scheduler.engine.model import Workflow, is_uuid
from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.owned_files import MAX_READ, owner_of
from bazzite_scheduler.storage.paths import data_home
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import SyncProblem, SyncReport
from bazzite_scheduler.triggers.desktop_entries import (
    Entry,
    EntryFolders,
    Place,
    desired_entries,
    desktop_settings,
    icon_value,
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


def _check_entry_folder(root: Path, place: Place) -> None:
    paths = (root,) if place is Place.LAUNCHER else (root.parent, root)
    if any(path.is_symlink() for path in paths):
        raise OSError(errno.ELOOP, "Desktop folder is a link")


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
            _check_entry_folder(root, place)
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
            _check_entry_folder(path.parent, entry.place)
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
    icons = data_home() / "icons"
    usable = [_with_available_icon(workflow, icons) for workflow in workflows]
    entries, problems = desired_entries(usable, folders, icons)
    report = reconcile_entries(entries, folders, refresh_launcher=True)
    cleanup = _prune_icons(icons, {workflow.id for workflow in workflows})
    return SyncReport(report.changes, (*problems, *report.problems, *cleanup))


MAX_ICON_BYTES = 1024 * 1024
_CUSTOM_ICONS = {".png", ".svg"}


class _DoctypeError(ValueError):
    pass


class _IconTree(ElementTree.TreeBuilder):
    def doctype(self, name: str, public_id: str | None, system_id: str | None) -> None:
        raise _DoctypeError("SVG icons cannot contain a document type declaration.")


def _is_svg(data: bytes) -> bool:
    try:
        parser = ElementTree.XMLParser(target=_IconTree())  # noqa: S314
        root = ElementTree.fromstring(data, parser=parser)  # noqa: S314
    except _DoctypeError:
        raise
    except ElementTree.ParseError, LookupError, ValueError:
        return False  # the last two are encodings the parser does not support
    return root.tag in {"svg", "{http://www.w3.org/2000/svg}svg"}


def _linked_icon_folder(folder: Path) -> bool:
    return folder.parent.is_symlink() or folder.is_symlink()


def install_custom_icon(workflow_id: str, data: bytes, suffix: str) -> str:
    if not is_uuid(workflow_id):
        raise ValueError("Invalid workflow ID.")
    suffix = suffix.lower()
    if not (0 < len(data) <= MAX_ICON_BYTES):
        raise ValueError("Choose an icon no larger than 1 MiB.")
    valid = (suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n")) or (
        suffix == ".svg" and _is_svg(data)
    )
    if not valid:
        raise ValueError("Choose a PNG or SVG image.")
    icons = data_home() / "icons"
    if _linked_icon_folder(icons):
        raise OSError(errno.ELOOP, "Icon folder is a link")
    write_atomic(icons / f"{workflow_id}{suffix}", data, mode=0o600)
    # ponytail: undo restores the earlier image only when its type differs, put a content hash in the file name and the schema when that is not enough.
    return f"custom{suffix}"


def _with_available_icon(workflow: Workflow, icons: Path) -> Workflow:
    settings = desktop_settings(workflow)
    if settings is None or settings.icon not in {"custom.png", "custom.svg"}:
        return workflow
    path = Path(icon_value(workflow.id, settings.icon, icons))
    if not _linked_icon_folder(icons) and not path.is_symlink() and path.is_file():
        return workflow
    desktop = {**(workflow.trigger.desktop or {}), "icon": ""}
    return replace(workflow, trigger=replace(workflow.trigger, desktop=desktop))


def remove_all_entries() -> SyncReport:
    """Remove generated entries while keeping stored workflows and their icons."""
    return reconcile_entries([], EntryFolders.defaults(), refresh_launcher=True)


def _prune_icons(folder: Path, active_ids: set[str]) -> list[SyncProblem]:
    stored = WorkflowStore()
    problems: list[SyncProblem] = []
    try:
        if _linked_icon_folder(folder):
            return problems
        for path in folder.iterdir():
            if (
                path.suffix in _CUSTOM_ICONS
                and is_uuid(path.stem)
                and path.stem not in active_ids
                and not stored.path(path.stem).exists()
                and not path.is_symlink()
                and path.is_file()
            ):
                path.unlink()
    except FileNotFoundError:
        pass
    except OSError as error:
        problems.append(SyncProblem(None, Place.LAUNCHER, _file_problem(error)))
    return problems
