"""Choose a theme icon or copy a small image selected through the file portal."""

from collections.abc import Callable
from pathlib import Path
from threading import Thread

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from bazzite_scheduler.triggers.desktop_sync import MAX_ICON_BYTES, install_custom_icon  # noqa: E402

ICONS = {
    "": "App icon",
    "applications-system": "Applications",
    "document-save": "Save",
    "edit-copy": "Copy",
    "folder": "Folder",
    "image-x-generic": "Image",
    "audio-x-generic": "Audio",
    "video-x-generic": "Video",
    "media-playback-start": "Play",
    "system-run": "Run",
    "view-refresh": "Refresh",
}


class DesktopIconChooser(Adw.PreferencesGroup):  # type: ignore[misc]
    def __init__(self, workflow_id: str, save: Callable[[str], None]) -> None:
        super().__init__()
        self._workflow_id = workflow_id
        self._save = save
        self._updating = False
        self._choice = Adw.ComboRow(
            title="Icon", model=Gtk.StringList.new(list(ICONS.values()))
        )
        self._choice.connect("notify::selected", self._changed)
        self.add(self._choice)
        self._file = Adw.ActionRow(title="Custom icon")
        button = Gtk.Button(label="Choose Image", valign=Gtk.Align.CENTER)
        button.connect("clicked", self._choose)
        self._file.add_suffix(button)
        self.add(self._file)

    def refresh(self, value: str) -> None:
        self._updating = True
        try:
            choices = tuple(ICONS)
            self._choice.set_selected(
                choices.index(value) if value in ICONS else Gtk.INVALID_LIST_POSITION
            )
            self._file.set_subtitle(
                "Custom image selected" if value.startswith("custom.") else ""
            )
        finally:
            self._updating = False

    def _changed(self, row: Adw.ComboRow, _property: object) -> None:
        if self._updating:
            return
        selected = row.get_selected()
        if selected < len(ICONS):
            self._save(tuple(ICONS)[selected])

    def _choose(self, _widget: Gtk.Widget) -> None:
        parent = self.get_root()
        if not isinstance(parent, Gtk.Window):
            return
        dialog = Gtk.FileDialog(title="Choose an icon")
        images = Gtk.FileFilter(name="PNG and SVG images")
        images.add_mime_type("image/png")
        images.add_mime_type("image/svg+xml")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dialog.set_filters(filters)
        dialog.open(parent, None, self._selected)

    def _selected(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            chosen = dialog.open_finish(result)
        except GLib.Error:
            return
        path = chosen.get_path()
        if path is None:
            self._file.set_subtitle("Choose an image on this computer.")
            return
        self._file.set_sensitive(False)
        self._choice.set_sensitive(False)

        def worker() -> None:
            source = Path(path)
            try:
                with source.open("rb") as stream:
                    data = stream.read(MAX_ICON_BYTES + 1)
                value = install_custom_icon(self._workflow_id, data, source.suffix)
            except ValueError as error:
                GLib.idle_add(self._loaded, None, str(error))
            except OSError:
                GLib.idle_add(self._loaded, None, "The icon could not be saved.")
            else:
                GLib.idle_add(self._loaded, value, "")

        Thread(target=worker, daemon=True).start()

    def _loaded(self, value: str | None, error: str) -> bool:
        self._file.set_sensitive(True)
        self._choice.set_sensitive(True)
        self._file.set_subtitle(error)
        if value is not None and self.get_root() is not None:
            self._save(value)
        return False
