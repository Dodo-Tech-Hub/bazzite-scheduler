"""Data and text encoding shared by desktop launchers and Quick Actions."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from bazzite_scheduler.engine.model import Trust, Workflow, WorkflowType, is_uuid
from bazzite_scheduler.storage.paths import host_data_home
from bazzite_scheduler.triggers import SyncProblem

APP_ID = "io.github.dodotechhub.bazzitescheduler"


class Place(StrEnum):
    DOLPHIN = "dolphin"
    FILES = "files"
    LAUNCHER = "launcher"


@dataclass(frozen=True)
class Entry:
    place: Place
    workflow_id: str
    path: Path
    mode: int
    content: str
    menu_name: str


@dataclass(frozen=True)
class EntryFolders:
    dolphin: Path
    files: Path
    launcher: Path

    @classmethod
    def defaults(cls) -> EntryFolders:
        data = host_data_home()
        return cls(
            data / "kio/servicemenus", data / "nautilus/scripts", data / "applications"
        )


@dataclass(frozen=True)
class DesktopKind:
    label: str
    dolphin_mime: str | None
    launcher_mime: str | None
    match: str | None


KINDS = {
    "files_and_folders": DesktopKind(
        "Files and folders",
        "all/all;",
        "application/octet-stream;inode/directory;",
        "exists",
    ),
    "files": DesktopKind("Files", "all/allfiles;", "application/octet-stream;", "file"),
    "folders": DesktopKind("Folders", "inode/directory;", "inode/directory;", "folder"),
    "images": DesktopKind("Images", "image/*;", "image/*;", "image/"),
    "audio": DesktopKind("Audio", "audio/*;", "audio/*;", "audio/"),
    "video": DesktopKind("Video", "video/*;", "video/*;", "video/"),
    "pdf": DesktopKind(
        "PDF", "application/pdf;", "application/pdf;", "application/pdf"
    ),
    "text": DesktopKind("Text", "text/*;", "text/*;", "text/"),
    "nothing": DesktopKind("Nothing", None, None, None),
}


@dataclass(frozen=True)
class DesktopSettings:
    kind: str
    file_managers: str = "dolphin_and_files"
    icon: str = ""
    show_progress_window: bool = False


def desktop_settings(workflow: Workflow) -> DesktopSettings | None:
    if workflow.type not in {WorkflowType.QUICK_ACTION, WorkflowType.APPLICATION}:
        return None
    settings = workflow.trigger.desktop
    if settings is None:
        default = (
            "files_and_folders"
            if workflow.type is WorkflowType.QUICK_ACTION
            else "nothing"
        )
        return DesktopSettings(kind=default)
    return DesktopSettings(
        kind=settings["kind"],
        file_managers=settings["file_managers"],
        icon=settings["icon"],
        show_progress_window=settings["show_progress_window"],
    )


def kind_label(kind: str) -> str:
    return KINDS[kind].label


def desktop_string(value: str) -> str:
    clean = "".join(
        char for char in value if ord(char) >= 32 and not 127 <= ord(char) <= 159
    )
    body = clean.lstrip(" ")
    return r"\s" * (len(clean) - len(body)) + body.replace("\\", r"\\")


def icon_value(workflow_id: str, icon: str, icons_dir: Path) -> str:
    if not is_uuid(workflow_id):
        raise ValueError("Invalid workflow ID.")
    if icon in {"custom.png", "custom.svg"}:
        return str(icons_dir / (workflow_id + Path(icon).suffix))
    return icon or APP_ID


Renderer = Callable[[Workflow, DesktopSettings, EntryFolders, Path], Entry]
RENDERERS: dict[Place, Renderer] = {}
_QUICK_ACTION_PLACES = {
    "dolphin_and_files": (Place.DOLPHIN, Place.FILES),
    "dolphin": (Place.DOLPHIN,),
    "files": (Place.FILES,),
}


def desired_entries(
    workflows: Sequence[Workflow], folders: EntryFolders, icons_dir: Path
) -> tuple[list[Entry], list[SyncProblem]]:
    entries: list[Entry] = []
    problems: list[SyncProblem] = []
    for workflow in sorted(
        workflows, key=lambda workflow: (workflow.created, workflow.id)
    ):
        if workflow.trust is not Trust.TRUSTED:
            continue
        settings = desktop_settings(workflow)
        if settings is None:
            continue
        places = (
            (Place.LAUNCHER,)
            if workflow.type is WorkflowType.APPLICATION
            else _QUICK_ACTION_PLACES[settings.file_managers]
        )
        for place in places:
            if (
                workflow.type is WorkflowType.QUICK_ACTION
                and settings.kind == "nothing"
            ):
                problems.append(
                    SyncProblem(
                        workflow.id, place, "Choose what the Quick Action receives."
                    )
                )
                continue
            renderer = RENDERERS.get(place)
            if renderer is not None:
                entries.append(renderer(workflow, settings, folders, icons_dir))
    return entries, problems
