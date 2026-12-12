"""Folder Action settings and candidate selection."""

import os
import stat
import unicodedata
from collections.abc import Callable, Set
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from bazzite_scheduler.engine.checks import Issue, IssueCode
from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage import paths
from bazzite_scheduler.storage.schema import load_packaged, validate
from bazzite_scheduler.triggers.event_model import (
    check_automatic_options,
    conditions_review_line,
    parse_options,
)

DRIVE_ROOTS = (Path("/run/media"), Path("/var/mnt"))

IGNORED_SUFFIXES = (
    ".part",
    ".partial",
    ".crdownload",
    ".download",
    ".tmp",
    ".!qB",
    "~",
)


@dataclass(frozen=True)
class FolderSettings:
    path: Path
    settle_seconds: int = 5
    include_hidden: bool = False


def is_ignored(name: str, *, include_hidden: bool = False) -> bool:
    return not include_hidden and (
        name.startswith(".") or name.endswith(IGNORED_SUFFIXES)
    )


def new_names(
    present: Set[str], remembered: Set[str], *, include_hidden: bool = False
) -> set[str]:
    return {
        name
        for name in present - remembered
        if not is_ignored(name, include_hidden=include_hidden)
    }


def real_folder(path: str | Path) -> Path:
    return Path(os.path.realpath(path))


def check_folder(path: str | Path) -> str | None:
    raw = str(path)
    if not Path(raw).is_absolute():
        return "Choose an absolute folder path."
    if problem := _path_text_problem(raw):
        return problem
    folder = real_folder(raw)
    if problem := _path_text_problem(str(folder)):
        return problem
    home = real_folder(Path.home())
    if not any(folder.is_relative_to(root) for root in (home, *DRIVE_ROOTS)):
        return "Choose a folder in your home folder or on a drive."
    protected = (
        home / ".var/app/io.github.dodotechhub.bazzitescheduler",
        paths.config_home(),
        paths.data_home(),
        paths.state_home(),
        paths.systemd_user_unit_dir(),
    )
    if any(folder.is_relative_to(real_folder(root)) for root in protected):
        return "Choose a folder outside the app data and systemd unit folders."
    return None


def _path_text_problem(path: str) -> str | None:
    if (
        path[-1].isspace()
        or "\\" in path
        or any(unicodedata.category(char) in {"Cc", "Cs"} for char in path)
    ):
        return "The folder path contains an unsupported character."
    if len(os.fsencode(path)) > 4096:
        return "The folder path is too long."
    return None


def nearest_mount(
    folder: Path, *, ismount: Callable[[Path], bool] = os.path.ismount
) -> Path | None:
    return next(
        (parent for parent in (folder, *folder.parents) if ismount(parent)), None
    )


def is_available(
    folder: Path,
    mount_point: Path | None = None,
    *,
    ismount: Callable[[Path], bool] = os.path.ismount,
) -> bool:
    try:
        if not folder.is_dir():
            return False
        mount = nearest_mount(folder, ismount=ismount)
    except OSError:
        return False
    if mount is None or (mount_point is not None and mount != mount_point):
        return False
    return all(
        mount != root and mount.is_relative_to(root)
        for root in DRIVE_ROOTS
        if folder.is_relative_to(root)
    )


def signature(path: Path) -> tuple[int, int] | tuple[int, int, int]:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        return info.st_size, info.st_mtime_ns
    return _directory_signature(path)


def _directory_signature(
    path: str | Path, parent_fd: int | None = None
) -> tuple[int, int, int]:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    try:
        count = size = 0
        newest = os.fstat(fd).st_mtime_ns
        with os.scandir(fd) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                count += 1
                size += info.st_size
                newest = max(newest, info.st_mtime_ns)
                if stat.S_ISDIR(info.st_mode):
                    nested_count, nested_size, nested_newest = _directory_signature(
                        entry.name, fd
                    )
                    count += nested_count
                    size += nested_size
                    newest = max(newest, nested_newest)
        return count, size, newest
    finally:
        os.close(fd)


def stored_folder(workflow: Workflow) -> FolderSettings:
    data = workflow.trigger.folder
    if data is None:
        raise ValueError("Choose a folder.")
    return FolderSettings(
        Path(data["path"]), data["settle_seconds"], data["include_hidden"]
    )


def folder_issues(workflow: Workflow, _now: datetime) -> list[Issue]:
    trigger = workflow.trigger
    if (
        trigger.folder is None
        or trigger.enabled is None
        or trigger.notify_on_failure is None
    ):
        return [Issue(IssueCode.MISSING_FOLDER, "Choose a folder.")]
    definitions = load_packaged("workflow-v1")["$defs"]
    if problem := validate(dict(trigger.folder), definitions["folder"]):
        return [Issue(IssueCode.BAD_FOLDER, str(problem))]
    if message := check_folder(trigger.folder["path"]):
        return [Issue(IssueCode.BAD_FOLDER, message)]
    return check_automatic_options(trigger.extra)


def review_line(workflow: Workflow) -> str:
    trigger = workflow.trigger
    folder = trigger.folder.get("path") if trigger.folder is not None else None
    lines = [f"Runs when files are added to {folder}" if folder else "Choose a folder."]
    if not check_automatic_options(trigger.extra) and (
        conditions := conditions_review_line(parse_options(trigger.extra))
    ):
        lines.append(conditions)
    return "\n".join(lines)
