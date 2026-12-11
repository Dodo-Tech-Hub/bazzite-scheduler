"""App preferences for generated desktop entries."""

from collections.abc import Callable

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402


def show_preferences(parent: Gtk.Window, remove: Callable[[], None]) -> None:
    dialog = Adw.PreferencesDialog(title="Preferences")
    page = Adw.PreferencesPage()
    group = Adw.PreferencesGroup(title="Desktop integration")
    row = Adw.ActionRow(
        title="Remove all desktop entries",
        subtitle="Entries return the next time you save a workflow or open the app.",
    )
    button = Gtk.Button(label="Remove…", valign=Gtk.Align.CENTER)
    row.add_suffix(button)
    group.add(row)
    page.add(group)
    dialog.add(page)

    def confirm(_button: Gtk.Button) -> None:
        prompt = Adw.AlertDialog(
            heading="Remove all desktop entries?",
            body="Your workflows, icons, and run history are kept. Entries return on the next save or app start unless you change the workflow type or delete it.",
        )
        prompt.add_response("cancel", "Cancel")
        prompt.add_response("remove", "Remove All Desktop Entries")
        prompt.set_default_response("cancel")
        prompt.set_close_response("cancel")
        prompt.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        prompt.connect("response::remove", lambda *_: remove())
        prompt.present(dialog)

    button.connect("clicked", confirm)
    dialog.present(parent)
