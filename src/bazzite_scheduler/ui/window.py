"""The main window: toast overlay, navigation view, remembered size, and screen reader announcements."""

import contextlib
from collections.abc import Callable
from dataclasses import replace
from importlib import resources

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import RunRecord  # noqa: E402
from bazzite_scheduler.storage import preferences  # noqa: E402
from bazzite_scheduler.storage.preferences import EditorPreferences  # noqa: E402
from bazzite_scheduler.storage.workflows import StoredWorkflow  # noqa: E402
from bazzite_scheduler.ui.start_page import StartPage  # noqa: E402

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
    ) -> None:
        super().__init__(application=application, title="Bazzite Scheduler")
        self.set_name("main-window")
        self.prefs = prefs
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

    def open_workflow(self, workflow_id: str) -> None:
        # ponytail: the editor page arrives with the editing tasks; until then opening only says so.
        self.toasts.add_toast(Adw.Toast(title="The editor is not available yet"))

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=text))
        self.announce(text)

    def announce(self, text: str) -> None:
        """Tell screen readers `text` (FR-068); never pass secrets."""
        Gtk.Accessible.announce(self, text, Gtk.AccessibleAnnouncementPriority.MEDIUM)

    def _on_close(self, _window: Adw.ApplicationWindow) -> bool:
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
