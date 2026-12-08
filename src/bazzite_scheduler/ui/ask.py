"""The question dialog behind the hidden `ask` command (research A9); the only `gi` file of the question path.

Reads nothing itself: `run(data)` gets the Question dictionary and prints one Answer JSON line.
Exit 0 answered (Escape and closing count as Cancel), 2 bad question, 3 no display.
"""

import sys
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

from bazzite_scheduler.engine.questions import Answer, Question  # noqa: E402

APP_ID = "io.github.dodotechhub.bazzitescheduler.ask"


class _Dialog:
    def __init__(self, question: Question) -> None:
        self.question = question
        self.answer = Answer(False, "")
        self.entry: Gtk.Entry | None = None
        self.ok: Gtk.Button | None = None

    def show(self, application: Adw.Application) -> None:
        question = self.question
        window = Adw.Window(application=application, title=question.title)
        window.set_modal(False)
        window.set_default_size(420, -1)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(18)
        label = Gtk.Label(label=question.message, wrap=True, xalign=0)
        box.append(label)
        if question.kind == "text":
            entry = Gtk.Entry(text=question.default_text)
            entry.set_visibility(not question.hide_typing)
            entry.connect("changed", lambda _: self._sync())
            entry.connect("activate", lambda _: self._finish(window, True))
            box.append(entry)
            self.entry = entry
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        stop = Gtk.Button(label=question.stop_label)
        stop.connect("clicked", lambda _: self._finish(window, False))
        ok = Gtk.Button(label=question.continue_label)
        ok.add_css_class("suggested-action")
        ok.connect("clicked", lambda _: self._finish(window, True))
        buttons.append(stop)
        buttons.append(ok)
        box.append(buttons)
        self.ok = ok
        self._sync()
        window.set_content(box)
        window.connect("close-request", lambda _: self._closed(window))
        controller = Gtk.ShortcutController()
        controller.add_shortcut(
            Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string("Escape"),
                Gtk.CallbackAction.new(lambda *_: self._finish(window, False)),
            )
        )
        window.add_controller(controller)
        window.present()

    def _sync(self) -> None:
        if self.ok is not None and self.entry is not None:
            empty = not self.entry.get_text()
            self.ok.set_sensitive(not (self.question.require_answer and empty))

    def _finish(self, window: Adw.Window, proceed: bool) -> bool:
        if proceed and self.ok is not None and not self.ok.get_sensitive():
            return True
        text = self.entry.get_text() if self.entry is not None else ""
        self.answer = Answer(proceed, text if proceed else "")
        window.destroy()
        return True

    def _closed(self, window: Adw.Window) -> bool:
        return False  # the answer stays Cancel unless a button set it


def run(data: dict[str, Any]) -> int:
    try:
        question = Question.from_dict(data)
    except ValueError:
        return 2
    if not Gtk.init_check():
        return 3
    dialog = _Dialog(question)
    application = Adw.Application(
        application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE
    )
    application.connect("activate", dialog.show)
    application.run([])
    sys.stdout.write(dialog.answer.to_json() + "\n")
    sys.stdout.flush()
    return 0
