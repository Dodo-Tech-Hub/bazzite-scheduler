"""Workflow types as plug-in points (research R12): tile texts, an optional header, and a start-view row status.

The module imports no `gi` at run time, so the pure parts of the editor can use it; 004 to 006 append their entries to `TYPES`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from bazzite_scheduler.engine.model import Workflow, WorkflowType
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.triggers.event_model import list_summary, parse_event_settings
from bazzite_scheduler.triggers.folder import review_line as folder_review_line
from bazzite_scheduler.triggers.schedule import review_line
from bazzite_scheduler.ui.model.document import Edit, WorkflowDocument

if TYPE_CHECKING:
    from gi.repository import Gtk


@dataclass(frozen=True)
class EditorContext:
    """What a type header may use: the open document, the registry, and the way to apply an edit."""

    document: WorkflowDocument
    registry: Registry
    edit: Callable[[Edit], bool]


@dataclass(frozen=True)
class TypeSupport:
    type: WorkflowType
    title: str
    icon_name: str
    tile_summary: str
    tile_description: str
    header: Callable[[EditorContext], Gtk.Widget] | None = None
    row_status: Callable[[Workflow], str | None] = lambda workflow: None


MANUAL = TypeSupport(
    type=WorkflowType.MANUAL,
    title="Manual",
    # ponytail: a stock symbolic icon, switch to an own icon with the packaging batch (T177 area).
    icon_name="media-playback-start-symbolic",
    tile_summary="Runs when you press Run or from the command line.",
    tile_description=(
        "A manual workflow runs only when you ask it to: press Run in the editor, "
        "or start it from a terminal with the bazzite-scheduler command."
    ),
)


def _schedule_header(context: EditorContext) -> Gtk.Widget:
    from bazzite_scheduler.ui.schedule_header import ScheduleHeader

    return ScheduleHeader(context)


SCHEDULED = TypeSupport(
    type=WorkflowType.SCHEDULED,
    title="Scheduled",
    icon_name="alarm-symbolic",
    tile_summary="Runs at times you choose.",
    tile_description="Run a workflow at a set time, when you log in, or after the computer starts.",
    header=_schedule_header,
    row_status=review_line,
)


def _event_header(context: EditorContext) -> Gtk.Widget:
    from bazzite_scheduler.ui.event_header import EventHeader

    return EventHeader(context)


def _event_status(workflow: Workflow) -> str | None:
    raw = workflow.trigger.extra.get("event")
    return (
        list_summary(parse_event_settings(raw))
        if raw is not None
        else "Event trigger needs setup."
    )


EVENT = TypeSupport(
    type=WorkflowType.EVENT,
    title="Event",
    icon_name="system-run-symbolic",
    tile_summary="Run when something happens.",
    tile_description="Run when the system, a connection, an app, or a device changes.",
    header=_event_header,
    row_status=_event_status,
)


def _folder_header(context: EditorContext) -> Gtk.Widget:
    from bazzite_scheduler.ui.folder_header import FolderHeader

    return FolderHeader(context)


FOLDER_ACTION = TypeSupport(
    type=WorkflowType.FOLDER_ACTION,
    title="Folder Action",
    icon_name="folder-symbolic",
    tile_summary="Runs when files or folders are added to a folder.",
    tile_description="Watch a folder and pass new files and folders to the workflow.",
    header=_folder_header,
    row_status=folder_review_line,
)


def _desktop_header(context: EditorContext) -> Gtk.Widget:
    from bazzite_scheduler.ui.desktop_header_parts import DesktopHeader

    return DesktopHeader(context)


QUICK_ACTION = TypeSupport(
    type=WorkflowType.QUICK_ACTION,
    title="Quick Action",
    icon_name="document-send-symbolic",
    tile_summary="Run on selected items in your file manager.",
    tile_description="Select files or folders in Dolphin or Files and run the workflow from its menu.",
    header=_desktop_header,
)


APPLICATION = TypeSupport(
    type=WorkflowType.APPLICATION,
    title="Application",
    icon_name="application-x-executable-symbolic",
    tile_summary="Open a workflow from your app launcher.",
    tile_description="Launch the workflow from your app menu or open files with it.",
    header=_desktop_header,
)


TYPES: list[TypeSupport] = [
    MANUAL,
    SCHEDULED,
    EVENT,
    FOLDER_ACTION,
    QUICK_ACTION,
    APPLICATION,
]


def support_for(workflow_type: WorkflowType) -> TypeSupport | None:
    return next((t for t in TYPES if t.type == workflow_type), None)


def type_title(workflow_type: WorkflowType) -> str:
    support = support_for(workflow_type)
    return support.title if support else workflow_type.value.replace("_", " ").title()


def type_status(workflow: Workflow) -> str | None:
    support = support_for(workflow.type)
    return support.row_status(workflow) if support else None


__all__ = ["EVENT", "MANUAL", "SCHEDULED", "TYPES", "EditorContext", "TypeSupport"]
