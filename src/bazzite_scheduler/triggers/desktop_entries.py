"""Data and text encoding shared by desktop launchers and Quick Actions."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

from bazzite_scheduler.engine.model import Trust, Workflow, WorkflowType, is_uuid
from bazzite_scheduler.storage.owned_files import marker_line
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


# ponytail: GNOME 51 needs explicit launcher types, extend these lists when more formats are requested or use wildcards when GIO supports them.
_IMAGES = "image/png;image/jpeg;image/gif;image/webp;image/svg+xml;image/bmp;image/tiff;image/avif;image/heif;"
_AUDIO = "audio/mpeg;audio/ogg;audio/flac;audio/mp4;audio/x-wav;audio/x-opus+ogg;"
_VIDEO = "video/mp4;video/webm;video/x-matroska;video/quicktime;video/x-msvideo;video/mpeg;video/ogg;"
_TEXT = "text/plain;text/html;text/css;text/csv;text/markdown;text/xml;"
_FILES = "application/octet-stream;application/pdf;" + _IMAGES + _AUDIO + _VIDEO + _TEXT

KINDS = {
    "files_and_folders": DesktopKind(
        "files and folders",
        "all/all;",
        _FILES + "inode/directory;",
        "exists",
    ),
    "files": DesktopKind("files", "all/allfiles;", _FILES, "file"),
    "folders": DesktopKind("folders", "inode/directory;", "inode/directory;", "folder"),
    "images": DesktopKind("image files", "image/*;", _IMAGES, "image/"),
    "audio": DesktopKind("audio files", "audio/*;", _AUDIO, "audio/"),
    "video": DesktopKind("video files", "video/*;", _VIDEO, "video/"),
    "pdf": DesktopKind(
        "PDF files", "application/pdf;", "application/pdf;", "application/pdf"
    ),
    "text": DesktopKind("text files", "text/*;", _TEXT, "text/"),
    "nothing": DesktopKind("nothing", None, None, None),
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
    label = KINDS[kind].label
    return label[0].upper() + label[1:]


def desktop_string(value: str) -> str:
    clean = _strip_controls(value)
    body = clean.lstrip(" ")
    return r"\s" * (len(clean) - len(body)) + body.replace("\\", r"\\")


def _strip_controls(value: str) -> str:
    return "".join(
        char for char in value if ord(char) >= 32 and not 127 <= ord(char) <= 159
    )


def icon_value(workflow_id: str, icon: str, icons_dir: Path) -> str:
    if not is_uuid(workflow_id):
        raise ValueError("Invalid workflow ID.")
    if icon in {"custom.png", "custom.svg"}:
        return str(icons_dir / (workflow_id + Path(icon).suffix))
    return icon or APP_ID


Renderer = Callable[[Workflow, DesktopSettings, EntryFolders, Path], Entry]
_QUICK_ACTION_PLACES = {
    "dolphin_and_files": (Place.DOLPHIN, Place.FILES),
    "dolphin": (Place.DOLPHIN,),
    "files": (Place.FILES,),
}


def desired_entries(
    workflows: Sequence[Workflow], folders: EntryFolders, icons_dir: Path
) -> tuple[list[Entry], list[SyncProblem]]:
    entries: list[Entry] = []
    used_names: set[str] = set()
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
                entry = renderer(workflow, settings, folders, icons_dir)
                if place is Place.FILES:
                    name = entry.menu_name
                    index = 2
                    while name in used_names:
                        name = f"{entry.menu_name} ({index})"
                        index += 1
                    used_names.add(name)
                    entry = replace(entry, menu_name=name, path=folders.files / name)
                entries.append(entry)
    return entries, problems


def clean_script_name(value: str) -> str:
    cleaned = _strip_controls(value).replace("/", "-").lstrip(" .").rstrip(" ~")
    clipped = cleaned[:100].encode("utf-8")[:200].decode("utf-8", errors="ignore")
    return clipped.rstrip(" ~") or "Workflow"


def _display_name(workflow: Workflow) -> str:
    return _strip_controls(workflow.name).strip()[:100] or "Workflow"


def _desktop_path(folder: Path, workflow_id: str) -> Path:
    if not is_uuid(workflow_id):
        raise ValueError("Invalid workflow ID.")
    return folder / f"bazzite-scheduler-{workflow_id}.desktop"


def render_dolphin(
    workflow: Workflow,
    settings: DesktopSettings,
    folders: EntryFolders,
    icons_dir: Path,
) -> Entry:
    path = _desktop_path(folders.dolphin, workflow.id)
    mime = KINDS[settings.kind].dolphin_mime
    if mime is None:
        raise ValueError("Choose what the Quick Action receives.")
    name = _display_name(workflow)
    icon = desktop_string(icon_value(workflow.id, settings.icon, icons_dir))
    content = (
        f"{marker_line(workflow.id)}\n"
        "[Desktop Entry]\n"
        "Type=Service\n"
        f"Name={desktop_string(name)}\n"
        "X-KDE-ServiceTypes=KonqPopupMenu/Plugin\n"
        f"MimeType={mime}\n"
        "X-KDE-Protocols=file\n"
        "Actions=run\n\n"
        "[Desktop Action run]\n"
        f"Name={desktop_string(name)}\n"
        f"Icon={icon}\n"
        f"Exec=flatpak run --command=bazzite-scheduler {APP_ID} run --trigger "
        f'"Quick Action (Dolphin)" {workflow.id} -- %F\n'
    )
    return Entry(Place.DOLPHIN, workflow.id, path, 0o700, content, name)


def render_launcher(
    workflow: Workflow,
    settings: DesktopSettings,
    folders: EntryFolders,
    icons_dir: Path,
) -> Entry:
    path = _desktop_path(folders.launcher, workflow.id)
    name = _display_name(workflow)
    icon = desktop_string(icon_value(workflow.id, settings.icon, icons_dir))
    mime = KINDS[settings.kind].launcher_mime
    command = f"flatpak run --command=bazzite-scheduler {APP_ID} run --trigger Application {workflow.id}"
    if mime is not None:
        command += f" -- %F\nMimeType={mime}"
    content = (
        f"{marker_line(workflow.id)}\n"
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={desktop_string(name)}\n"
        "Comment=Workflow made with Bazzite Scheduler\n"
        f"Icon={icon}\n"
        f"Exec={command}\n"
        "Categories=Utility;\n"
        "Terminal=false\n"
        "StartupNotify=false\n"
    )
    return Entry(Place.LAUNCHER, workflow.id, path, 0o600, content, name)


_FILES_SCRIPT_BODY = r"""refuse_remote() {
    printf '%s\n' '{"id": "not-local", "title": "Bazzite Scheduler", "body": "Quick Actions work only on files on this computer."}' |
        flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler notify
    exit 0
}
refuse_selection() {
    printf '%s\n' '{"id": "invalid-selection", "title": "Bazzite Scheduler", "body": "Files could not pass the selection safely. Nothing ran."}' |
        flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler notify
    exit 0
}
# GVFS can give remote items local-looking paths. Check every encoded URI before using any path.
set -f
IFS='
'
for uri in ${NAUTILUS_SCRIPT_SELECTED_URIS:-}; do
    case $uri in
        file:///*) ;;
        *) refuse_remote ;;
    esac
done
case ${NAUTILUS_SCRIPT_SELECTED_URIS:-} in
    *%25*)
        # Files can expand percent codes in arguments. Recover names from the encoded selection.
        count=$#
        set -- $NAUTILUS_SCRIPT_SELECTED_URIS
        [ "$#" -eq "$count" ] || refuse_selection ;;
    *)
        if [ "$#" -eq 0 ] && [ -n "${NAUTILUS_SCRIPT_SELECTED_URIS:-}" ]; then
            refuse_remote
        fi
        for arg do
            case $arg in
                '') refuse_selection ;;
                /*) ;;
                *) arg=$PWD/$arg ;;
            esac
            set -- "$@" "$arg"
            shift
        done ;;
esac
exec flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run --trigger "Quick Action (Files)" {workflow_id} -- "$@"
"""


def render_files(
    workflow: Workflow,
    _settings: DesktopSettings,
    folders: EntryFolders,
    _icons_dir: Path,
) -> Entry:
    if not is_uuid(workflow.id):
        raise ValueError("Invalid workflow ID.")
    name = clean_script_name(workflow.name)
    body = _FILES_SCRIPT_BODY.replace("{workflow_id}", workflow.id)
    content = f"#!/bin/sh\n{marker_line(workflow.id)}\n{body}"
    return Entry(Place.FILES, workflow.id, folders.files / name, 0o700, content, name)


RENDERERS: dict[Place, Renderer] = {
    Place.DOLPHIN: render_dolphin,
    Place.FILES: render_files,
    Place.LAUNCHER: render_launcher,
}


def review_line(workflow: Workflow) -> str:
    settings = desktop_settings(workflow)
    if settings is None:
        return ""
    name = _display_name(workflow)
    if workflow.type is WorkflowType.APPLICATION:
        return f"Adds “{name}” to the app launcher."
    if settings.kind == "nothing":
        return "Choose what the Quick Action receives."
    menu = {
        "dolphin_and_files": "Dolphin and Files menus",
        "dolphin": "Dolphin menu",
        "files": "Files menu",
    }[settings.file_managers]
    return f"Adds “{name}” to the {menu} for {KINDS[settings.kind].label}."
