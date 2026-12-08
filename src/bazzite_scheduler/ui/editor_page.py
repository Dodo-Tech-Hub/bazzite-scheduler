"""The `editor` navigation page: header bar, library, and canvas.

Minimal for now: Run, Step, Stop, the log pane, banners, and the status line arrive with the run feedback tasks.
"""

from collections.abc import Callable, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, GObject, Gtk  # noqa: E402

from bazzite_scheduler import triggers  # noqa: E402
from bazzite_scheduler.engine.registry import Registry  # noqa: E402
from bazzite_scheduler.storage.preferences import EditorPreferences  # noqa: E402
from bazzite_scheduler.ui.autosave import Autosave  # noqa: E402
from bazzite_scheduler.ui.canvas import Canvas  # noqa: E402
from bazzite_scheduler.ui.library_pane import LibraryPane  # noqa: E402
from bazzite_scheduler.ui.model.canvas import CanvasModel  # noqa: E402
from bazzite_scheduler.ui.model.document import (  # noqa: E402
    AddAction,
    RenameWorkflow,
    WorkflowDocument,
)
from bazzite_scheduler.ui.model.library import LibraryModel  # noqa: E402
from bazzite_scheduler.ui.model.run_session import RunSession  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext, type_title  # noqa: E402

PREFS_DELAY_MS = 400


class EditorPage(Adw.NavigationPage):
    def __init__(
        self,
        document: WorkflowDocument,
        autosave: Autosave,
        registry: Registry,
        prefs: EditorPreferences,
        update_prefs: Callable[..., None],
        workflow_choices: Callable[[], Sequence[tuple[str, str]]],
        session: RunSession | None = None,
        collapsed: set[str] | None = None,
        selected: str | None = None,
    ) -> None:
        # No page tag: a popped page lingers a moment, and a second page with the tag "editor" would clash.
        super().__init__(title=document.workflow.name)
        self.set_name("editor")
        self.document = document
        self.autosave = autosave
        self.registry = registry
        self._update_prefs = update_prefs
        self._prefs_timer = 0
        self.session = session if session is not None else RunSession()
        self.model = CanvasModel(document, registry, self.session, triggers.TYPE_RULES)
        self.model.collapsed = set(collapsed or ())
        self.model.selected = selected
        self.library_model = LibraryModel(registry, prefs.library_category)
        self.context = EditorContext(document, registry, document.apply)
        self._category = self.library_model.category

        view = Adw.ToolbarView()
        header = Adw.HeaderBar(show_back_button=False)
        back = Gtk.Button(icon_name="go-previous-symbolic", action_name="win.back")
        back.update_property([Gtk.AccessibleProperty.LABEL], ["Back to Workflows"])
        self.library_toggle = Gtk.ToggleButton(
            icon_name="sidebar-show-symbolic", active=prefs.library_shown
        )
        self.library_toggle.update_property(
            [Gtk.AccessibleProperty.LABEL], ["Show Library"]
        )
        self.library_toggle.set_tooltip_text("Show Library")
        self.library_toggle.connect("toggled", self._library_toggled)
        header.pack_start(back)
        header.pack_start(self.library_toggle)
        self.name_label = Gtk.EditableLabel(text=document.workflow.name)
        self.name_label.set_name("workflow-name")
        self.name_label.update_property(
            [Gtk.AccessibleProperty.LABEL], ["Workflow Name"]
        )
        self.name_label.connect("notify::editing", self._name_editing)
        self.type_label = Gtk.Label(
            label=type_title(document.workflow.type), css_classes=["dim-label"]
        )
        title = Gtk.Box(spacing=8)
        title.append(self.name_label)
        title.append(self.type_label)
        header.set_title_widget(title)
        view.add_top_bar(header)

        self.library = LibraryPane(
            self.library_model,
            self.add_action,
            lambda expanded: update_prefs(description_expanded=expanded),
            prefs.description_expanded,
        )
        self.canvas = Canvas(
            self.model, document, self.context, workflow_choices, self.add_action_at
        )
        self.paned = Gtk.Paned(
            orientation=Gtk.Orientation.HORIZONTAL,
            start_child=self.library,
            end_child=self.canvas,
            resize_start_child=False,
            shrink_start_child=False,
            shrink_end_child=False,
            position=prefs.library_width,
        )
        self.paned.set_name("editor-paned")
        self.library.set_visible(prefs.library_shown)
        self.paned.connect("notify::position", self._position_changed)
        view.set_content(self.paned)
        self.set_child(view)
        document.subscribe(self._document_changed)
        self.library_model.subscribe(self._library_changed)

    def _library_changed(self) -> None:
        # Only a picked category is remembered, not the All Actions a search switches to.
        model = self.library_model
        if not model.query.strip() and model.category != self._category:
            self._category = model.category
            self._update_prefs(library_category=model.category)

    # Header

    def _document_changed(self) -> None:
        name = self.document.workflow.name
        self.set_title(name)
        if not self.name_label.get_editing() and self.name_label.get_text() != name:
            self.name_label.set_text(name)

    def _name_editing(
        self, label: Gtk.EditableLabel, _pspec: GObject.ParamSpec
    ) -> None:
        if not label.get_editing():
            self.document.apply(RenameWorkflow(label.get_text()))
            self.document.end_merge()
            label.set_text(self.document.workflow.name)

    def focus_name(self) -> None:
        """Put the cursor in the name field (a new workflow)."""
        self.name_label.start_editing()

    # Library visibility and width (FR-024)

    @property
    def library_shown(self) -> bool:
        return bool(self.library.get_visible())

    def set_library_shown(self, shown: bool) -> None:
        self.library_toggle.set_active(shown)

    def toggle_library(self) -> None:
        self.set_library_shown(not self.library_shown)

    def _library_toggled(self, toggle: Gtk.ToggleButton) -> None:
        shown = toggle.get_active()
        self.library.set_visible(shown)
        self._update_prefs(library_shown=shown)

    def _position_changed(self, *_args: object) -> None:
        if not self.library_shown:
            return
        if self._prefs_timer:
            GLib.source_remove(self._prefs_timer)
        self._prefs_timer = GLib.timeout_add(PREFS_DELAY_MS, self._save_width)

    def _save_width(self) -> bool:
        self._prefs_timer = 0
        self._update_prefs(library_width=self.paned.get_position())
        return False

    # Adding actions (FR-023)

    def add_action(self, definition_id: str) -> bool:
        """Add after the selected card, or at the end, and select the new card."""
        return self.add_action_at(definition_id, self.model.insertion_index())

    def add_action_at(self, definition_id: str, index: int) -> bool:
        edit = AddAction(definition_id, index)
        if not self.document.apply(edit):
            return False
        self.model.select(edit.action_id)
        GLib.idle_add(self._reveal, edit.action_id)
        return True

    def _reveal(self, action_id: str) -> bool:
        self.canvas.reveal(action_id)
        return False

    def close(self) -> None:
        """Save what is pending and stop watching the document."""
        if self._prefs_timer:
            GLib.source_remove(self._prefs_timer)
            self._prefs_timer = 0
            self._save_width()
        self.autosave.close()


__all__ = ["EditorPage"]
