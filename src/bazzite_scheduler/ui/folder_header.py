"""Folder picker, watch switch, and automatic options for Folder Actions."""

from dataclasses import replace

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import TriggerSettings, Trust  # noqa: E402
from bazzite_scheduler.triggers import probes  # noqa: E402
from bazzite_scheduler.triggers.event_model import (  # noqa: E402
    AutomaticOptions,
    parse_options,
    serialize_options,
)
from bazzite_scheduler.triggers.folder import (  # noqa: E402
    check_folder,
    is_available,
    real_folder,
)
from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus  # noqa: E402
from bazzite_scheduler.ui.conditions_section import ConditionsSection  # noqa: E402
from bazzite_scheduler.ui.model.conditions_form import AUTOMATIC_SWITCHES  # noqa: E402
from bazzite_scheduler.ui.model.document import SetTriggerSettings  # noqa: E402
from bazzite_scheduler.ui.model.folder_header import state_text  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext  # noqa: E402


class FolderHeader(Gtk.Box):  # type: ignore[misc]
    def __init__(self, context: EditorContext) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.context = context
        self._status: WorkflowStatus | None = None
        self._refreshing = False

        chooser = Gtk.Box(spacing=6)
        chooser.append(
            Gtk.Label(
                label="Folder Action receives files and folders added to", wrap=True
            )
        )
        self.folder = Gtk.Button(label="Choose folder", name="folder-choose")
        self.folder.connect("clicked", self._choose)
        chooser.append(self.folder)
        self.append(chooser)
        self._message = Gtk.Label(xalign=0, wrap=True)
        self.append(self._message)

        group = Adw.PreferencesGroup()
        self.append(group)
        self.watch = Adw.SwitchRow(title="Watch this folder", name="folder-enabled")
        self.watch.connect("notify::active", self._watch_changed)
        group.add(self.watch)
        options = Adw.ExpanderRow(title="More options")
        group.add(options)
        self._settle = Adw.SpinRow.new_with_range(1, 300, 1)
        self._settle.set_title("Wait until files stop changing")
        self._settle.set_subtitle("Seconds")
        self._settle.connect("notify::value", self._settle_changed)
        options.add_row(self._settle)
        self._hidden = Adw.SwitchRow(title="Include hidden and temporary files")
        self._hidden.connect("notify::active", self._hidden_changed)
        options.add_row(self._hidden)
        self._notify = Adw.SwitchRow(title="Notify when a run fails")
        self._notify.connect("notify::active", self._notify_changed)
        options.add_row(self._notify)
        self._automatic: dict[str, Adw.SwitchRow] = {}
        for key, title in AUTOMATIC_SWITCHES:
            row = Adw.SwitchRow(title=title)
            row.connect("notify::active", self._automatic_changed, key)
            self._automatic[key] = row
            options.add_row(row)
        self._conditions = ConditionsSection(
            parse_options(context.document.workflow.trigger.extra),
            probes.capabilities(),
            lambda conditions: self._save_options(
                replace(parse_options(self._trigger.extra), conditions=conditions)
            ),
        )
        self.append(self._conditions)
        self._state = Gtk.Label(xalign=0, wrap=True)
        self.append(self._state)
        self.refresh()

    @property
    def _trigger(self) -> TriggerSettings:
        return self.context.document.workflow.trigger

    def set_status(self, status: WorkflowStatus | None) -> None:
        self._status = status
        self.refresh()

    def refresh(self) -> None:
        self._refreshing = True
        try:
            workflow = self.context.document.workflow
            trigger = workflow.trigger
            folder = trigger.folder
            path = folder["path"] if folder else None
            editable = not self.context.document.read_only
            self.folder.set_sensitive(editable)
            self.folder.set_label(
                real_folder(path).name or "/" if path else "Choose folder"
            )
            self.folder.set_tooltip_text(path)
            self.folder.update_property(
                [Gtk.AccessibleProperty.LABEL],
                [f"Choose folder, current folder: {path}" if path else "Choose folder"],
            )
            reason = ""
            if workflow.trust is not Trust.TRUSTED:
                reason = "Review the workflow before watching a folder."
            elif path is None:
                reason = "Choose a folder first."
            elif problem := check_folder(path):
                reason = problem
            elif not is_available(real_folder(path)) or (
                self._status is not None
                and self._status.state is ScheduleState.NOT_AVAILABLE
                and self._status.reason == path
            ):
                reason = "Folder not available"
            self.watch.set_subtitle(reason)
            self.watch.set_sensitive(editable and (not reason or bool(trigger.enabled)))
            self.watch.set_active(bool(trigger.enabled))
            self._settle.set_sensitive(editable and folder is not None)
            self._settle.set_value(folder["settle_seconds"] if folder else 5)
            self._hidden.set_sensitive(editable and folder is not None)
            self._hidden.set_active(folder["include_hidden"] if folder else False)
            self._notify.set_sensitive(editable)
            self._notify.set_active(bool(trigger.notify_on_failure))
            options = parse_options(trigger.extra)
            for key, row in self._automatic.items():
                row.set_sensitive(editable)
                row.set_active(bool(trigger.extra.get(key, False)))
            self._conditions.set_sensitive(editable)
            self._conditions.refresh(options)
            self._state.set_text(state_text(workflow, self._status))
        finally:
            self._refreshing = False

    def _choose(self, _button: Gtk.Button) -> None:
        window = self.get_root()
        if not isinstance(window, Gtk.Window):
            return
        dialog = Gtk.FileDialog(title="Choose a folder")
        dialog.select_folder(window, None, self._chosen)

    def _chosen(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            file = dialog.select_folder_finish(result)
        except GLib.Error:
            return
        if self.get_root() is None or self.context.document.read_only:
            return
        path = file.get_path()
        problem = (
            check_folder(path)
            if path
            else "Choose a folder in your home folder or on a drive."
        )
        self._message.set_text(problem or "")
        if path and not problem:
            folder = {
                "settle_seconds": 5,
                "include_hidden": False,
                **(self._trigger.folder or {}),
            }
            folder["path"] = str(real_folder(path))
            self.context.edit(SetTriggerSettings(replace(self._trigger, folder=folder)))

    def _watch_changed(self, row: Adw.SwitchRow, _property: object) -> None:
        if not self._refreshing:
            self.context.edit(
                SetTriggerSettings(replace(self._trigger, enabled=row.get_active()))
            )

    def _settle_changed(self, row: Adw.SpinRow, _property: object) -> None:
        if not self._refreshing and self._trigger.folder is not None:
            folder = {**self._trigger.folder, "settle_seconds": int(row.get_value())}
            self.context.edit(SetTriggerSettings(replace(self._trigger, folder=folder)))

    def _hidden_changed(self, row: Adw.SwitchRow, _property: object) -> None:
        if not self._refreshing and self._trigger.folder is not None:
            folder = {**self._trigger.folder, "include_hidden": row.get_active()}
            self.context.edit(SetTriggerSettings(replace(self._trigger, folder=folder)))

    def _notify_changed(self, row: Adw.SwitchRow, _property: object) -> None:
        if not self._refreshing:
            self.context.edit(
                SetTriggerSettings(
                    replace(self._trigger, notify_on_failure=row.get_active())
                )
            )

    def _automatic_changed(
        self, row: Adw.SwitchRow, _property: object, key: str
    ) -> None:
        if not self._refreshing:
            extra = {**self._trigger.extra, key: row.get_active()}
            self.context.edit(SetTriggerSettings(replace(self._trigger, extra=extra)))

    def _save_options(self, options: AutomaticOptions) -> None:
        extra = {**self._trigger.extra, **serialize_options(options)}
        self.context.edit(SetTriggerSettings(replace(self._trigger, extra=extra)))
