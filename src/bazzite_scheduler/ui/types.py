"""Workflow types as plug-in points (research R12): tile texts, an optional header, and a start-view row status.

The module imports no `gi` at run time, so the pure parts of the editor can use it; 004 to 006 append their entries to `TYPES`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from bazzite_scheduler.engine.model import Workflow, WorkflowType
from bazzite_scheduler.engine.registry import Registry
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

TYPES: list[TypeSupport] = [MANUAL]


def support_for(workflow_type: WorkflowType) -> TypeSupport | None:
    return next((t for t in TYPES if t.type == workflow_type), None)


def type_title(workflow_type: WorkflowType) -> str:
    support = support_for(workflow_type)
    return support.title if support else workflow_type.value.replace("_", " ").title()


def type_status(workflow: Workflow) -> str | None:
    support = support_for(workflow.type)
    return support.row_status(workflow) if support else None


__all__ = ["MANUAL", "TYPES", "EditorContext", "TypeSupport"]
