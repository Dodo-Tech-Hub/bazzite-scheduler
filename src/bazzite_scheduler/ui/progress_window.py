"""Optional progress window for a desktop-started workflow."""

from collections.abc import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from bazzite_scheduler.engine.events import (  # noqa: E402
    ActionFailed,
    ActionFinished,
    ActionSkipped,
    ActionStarted,
    Event,
)
from bazzite_scheduler.engine.model import RunRecord, RunResult  # noqa: E402
from bazzite_scheduler.ui.notifications import APP_ID  # noqa: E402


def new_application() -> Adw.Application | None:
    if not Gtk.init_check():
        return None
    return Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)


class ProgressWindow(Adw.Window):  # type: ignore[misc]
    def __init__(
        self,
        application: Gio.Application,
        name: str,
        total: int,
        stop: Callable[[], None],
    ) -> None:
        super().__init__(
            application=application, title=name, default_width=360, resizable=False
        )
        self._application = application
        self._total = total
        self._completed = 0
        self._record: RunRecord | None = None
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        body = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=16,
            margin_bottom=16,
            margin_start=16,
            margin_end=16,
        )
        view.set_content(body)
        self.set_content(view)
        self._current = Gtk.Label(label="Starting…", xalign=0, wrap=True)
        body.append(self._current)
        self._progress = Gtk.ProgressBar(show_text=True)
        body.append(self._progress)
        self._update_bar()
        buttons = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        body.append(buttons)
        self._stop = Gtk.Button()
        self._stop.set_child(
            Adw.ButtonContent(icon_name="media-playback-stop-symbolic", label="Stop")
        )
        self._stop.connect("clicked", lambda *_: stop())
        buttons.append(self._stop)
        self._details = Gtk.Button(label="Show Details", visible=False)
        self._details.connect("clicked", self._show_details)
        buttons.append(self._details)

    def _update_bar(self) -> None:
        self._progress.set_fraction(self._completed / self._total if self._total else 0)
        self._progress.set_text(f"{self._completed} of {self._total} actions")

    def observe(self, event: Event) -> None:
        if isinstance(event, ActionStarted):
            self._current.set_text(event.name)
        elif isinstance(event, ActionFinished | ActionSkipped):
            self._completed = min(self._completed + 1, self._total)
            self._update_bar()
        elif isinstance(event, ActionFailed):
            self._current.set_text(event.message)

    def finish(self, record: RunRecord | None) -> None:
        if record is None or record.result is not RunResult.FAILED:
            self.close()
            return
        self._record = record
        self._current.set_text(record.message or "Open the run log for details.")
        self._stop.set_visible(False)
        self._details.set_visible(True)

    def _show_details(self, _button: Gtk.Button) -> None:
        bus = self._application.get_dbus_connection()
        if bus is None or self._record is None:
            return
        target = f"{self._record.workflow_id}/{self._record.run_id}"
        bus.call(
            APP_ID,
            "/" + APP_ID.replace(".", "/"),
            "org.freedesktop.Application",
            "ActivateAction",
            GLib.Variant("(sava{sv})", ("show-run", [GLib.Variant("s", target)], {})),
            None,
            Gio.DBusCallFlags.NONE,
            -1,
            None,
            None,
            None,
        )
