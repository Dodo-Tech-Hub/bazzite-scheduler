"""The main window: toast overlay, navigation view, remembered size, and screen reader announcements."""

import contextlib
import uuid
from collections.abc import Callable
from dataclasses import replace
from importlib import resources
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import RunRecord, Trust, Workflow, WorkflowType  # noqa: E402
from bazzite_scheduler.engine.registry import Registry  # noqa: E402
from bazzite_scheduler.storage import preferences  # noqa: E402
from bazzite_scheduler.storage.preferences import EditorPreferences  # noqa: E402
from bazzite_scheduler.storage.workflows import (  # noqa: E402
    StoredWorkflow,
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.ui.autosave import Autosave  # noqa: E402
from bazzite_scheduler.ui.editor_page import EditorPage  # noqa: E402
from bazzite_scheduler.ui.model.document import UNTITLED, WorkflowDocument  # noqa: E402
from bazzite_scheduler.ui.model.run_session import RunSession  # noqa: E402
from bazzite_scheduler.ui.start_page import StartPage  # noqa: E402
from bazzite_scheduler.ui.type_picker import TypePicker  # noqa: E402

_css_loaded = False


def load_css() -> None:
    """Add the app stylesheet to the display once."""
    global _css_loaded
    display = Gdk.Display.get_default()
    if _css_loaded or display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(
        resources.files("bazzite_scheduler").joinpath("ui/style.css").read_text("utf-8")
    )
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    _css_loaded = True


class MainWindow(Adw.ApplicationWindow):
    def __init__(
        self,
        application: Adw.Application,
        prefs: EditorPreferences,
        list_workflows: Callable[[], list[StoredWorkflow]],
        active: Callable[[str], str | None],
        latest: Callable[[str], RunRecord | None],
        store: WorkflowStore,
        registry: Registry,
        sync: Callable[[str | None], None],
    ) -> None:
        super().__init__(application=application, title="Bazzite Scheduler")
        self.set_name("main-window")
        self.prefs = prefs
        self.store = store
        self.registry = registry
        self._sync = sync
        self.editor: EditorPage | None = None
        # One editor session per workflow id for as long as the app runs: run state, selected card, collapsed cards (FR-038).
        self.sessions: dict[str, tuple[RunSession, set[str], str | None]] = {}
        self.set_size_request(600, 480)
        self.set_default_size(prefs.window_width, prefs.window_height)
        if prefs.window_maximized:
            self.maximize()
        load_css()
        self.toasts = Adw.ToastOverlay()
        self.toasts.set_name("toasts")
        self.navigation = Adw.NavigationView()
        self.navigation.set_name("navigation")
        self.start_page = StartPage(list_workflows, active, latest, self.open_workflow)
        self.navigation.add(self.start_page)
        self.toasts.set_child(self.navigation)
        self.set_content(self.toasts)
        self.connect("close-request", self._on_close)
        self.navigation.connect("popped", self._popped)
        self.navigation.connect("notify::visible-page", lambda *_: self._sync_actions())
        self.back_action = Gio.SimpleAction.new("back", None)
        self.back_action.connect("activate", lambda *_: self.go_back())
        self.add_action(self.back_action)
        self.library_action = Gio.SimpleAction.new("toggle-library", None)
        self.library_action.connect(
            "activate", lambda *_: self.editor and self.editor.toggle_library()
        )
        self.add_action(self.library_action)
        self._sync_actions()

    def _sync_actions(self) -> None:
        shown = self.editor is not None
        self.back_action.set_enabled(shown)
        self.library_action.set_enabled(shown)

    # Editor

    def update_prefs(self, **changes: Any) -> None:
        """Remember window and editor preferences right away."""
        self.prefs = replace(self.prefs, **changes)
        with contextlib.suppress(OSError):
            preferences.save(self.prefs)

    def show_type_picker(self) -> None:
        TypePicker(self.create_workflow).present(self)

    def create_workflow(self, workflow_type: WorkflowType) -> None:
        """Save an empty trusted workflow and open it with the name field focused (FR-013)."""
        workflow = Workflow(
            id=str(uuid.uuid4()), name=UNTITLED, type=workflow_type, trust=Trust.TRUSTED
        )
        try:
            self.store.save(workflow)
        except (OSError, ValueError) as error:
            self.toast(f"The workflow could not be created: {error}")
            return
        self._sync(workflow.id)
        self.start_page.refresh()
        self.open_workflow(workflow.id, focus_name=True)

    def open_workflow(self, workflow_id: str, focus_name: bool = False) -> None:
        if self.editor is not None:
            return
        try:
            workflow = self.store.load(workflow_id)
        except (WorkflowLoadError, WorkflowNotFound) as error:
            self.toast(
                f"This workflow cannot be opened: {getattr(error, 'problem', error)}"
            )
            return
        document = WorkflowDocument(workflow, self.registry)
        session, collapsed, selected = self.sessions.get(
            workflow_id, (None, None, None)
        )
        autosave = Autosave(document, self.store, self._sync)
        self.editor = EditorPage(
            document,
            autosave,
            self.registry,
            self.prefs,
            self.update_prefs,
            lambda: [
                (s.id, s.workflow.name)
                for s in self.store.list()
                if s.workflow is not None
            ],
            session,
            collapsed,
            selected,
        )
        self.navigation.push(self.editor)
        self._sync_actions()
        if focus_name:
            self.editor.focus_name()

    def go_back(self) -> None:
        if self.editor is not None:
            self.editor.autosave.flush()
            self.navigation.pop()

    def _popped(
        self, _navigation: Adw.NavigationView, _page: Adw.NavigationPage
    ) -> None:
        if self.editor is not None:
            editor = self.editor
            editor.close()
            self.sessions[editor.document.workflow.id] = (
                editor.session,
                editor.model.collapsed,
                editor.model.selected,
            )
            self.editor = None
        self.start_page.refresh()
        self._sync_actions()

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=text))
        self.announce(text)

    def announce(self, text: str) -> None:
        """Tell screen readers `text` (FR-068); never pass secrets."""
        Gtk.Accessible.announce(self, text, Gtk.AccessibleAnnouncementPriority.MEDIUM)

    def _on_close(self, _window: Adw.ApplicationWindow) -> bool:
        if self.editor is not None:
            self.editor.autosave.flush()
        width, height = self.get_default_size()
        maximized = self.is_maximized()
        # A maximized window keeps the last unmaximized size.
        updated = replace(
            self.prefs,
            window_maximized=maximized,
            **(
                {}
                if maximized or width <= 0 or height <= 0
                else {"window_width": width, "window_height": height}
            ),
        )
        self.prefs = updated
        with contextlib.suppress(OSError):
            preferences.save(updated)
        return False
