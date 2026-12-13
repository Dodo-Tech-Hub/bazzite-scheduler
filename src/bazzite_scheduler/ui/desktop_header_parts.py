"""Shared controls for Quick Action and Application workflow types."""

from collections.abc import Sequence
from dataclasses import asdict, replace

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import WorkflowType  # noqa: E402
from bazzite_scheduler.storage.paths import data_home  # noqa: E402
from bazzite_scheduler.storage.workflows import WorkflowStore  # noqa: E402
from bazzite_scheduler.triggers import SyncProblem  # noqa: E402
from bazzite_scheduler.triggers.desktop_entries import (  # noqa: E402
    EntryFolders,
    desired_entries,
    desktop_settings,
    kind_label,
)
from bazzite_scheduler.ui.desktop_icon_chooser import DesktopIconChooser  # noqa: E402
from bazzite_scheduler.ui.model.desktop_header import (  # noqa: E402
    FILE_MANAGERS,
    header_for,
    problem_lines,
)
from bazzite_scheduler.ui.model.document import SetTriggerSettings  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext  # noqa: E402


class DesktopHeader(Gtk.Box):  # type: ignore[misc]
    def __init__(self, context: EditorContext) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.context = context
        self._updating = False
        workflow = context.document.workflow
        view = header_for(workflow)
        if view is None:
            raise ValueError("A desktop workflow is required.")
        self._kinds = view.kinds
        # Only for the number after a duplicate name. Read once, because refresh() runs on every edit.
        self._others = [
            row.workflow
            for row in WorkflowStore().list()
            if row.workflow is not None and row.workflow.id != workflow.id
        ]
        self._sentence = Gtk.Label(xalign=0, wrap=True)
        self.append(self._sentence)
        group = Adw.PreferencesGroup()
        self.append(group)

        self._kind = Adw.ComboRow(
            title="Receives",
            model=Gtk.StringList.new([kind_label(kind) for kind in self._kinds]),
        )
        self._kind.connect("notify::selected", self._kind_changed)
        group.add(self._kind)
        self._managers: dict[str, Gtk.ToggleButton] = {}
        if workflow.type is WorkflowType.QUICK_ACTION:
            row = Adw.ActionRow(title="File managers")
            choices = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)
            first = None
            for option, label in FILE_MANAGERS.items():
                chip = Gtk.ToggleButton(label=label, css_classes=["pill"])
                if first is None:
                    first = chip
                else:
                    chip.set_group(first)
                chip.connect("toggled", self._managers_changed, option)
                choices.append(chip)
                self._managers[option] = chip
            row.add_suffix(choices)
            group.add(row)

        self._progress = Adw.SwitchRow(title="Show progress window")
        self._progress.connect("notify::active", self._progress_changed)
        group.add(self._progress)
        self._icon = DesktopIconChooser(workflow.id, lambda icon: self._save(icon=icon))
        self.append(self._icon)
        self._name = Gtk.Label(xalign=0, wrap=True)
        self.append(self._name)
        self._notes = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        self.append(self._notes)
        self._problems = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.append(self._problems)
        self._retry = Gtk.Button(
            label="Try Again",
            action_name="app.retry-desktop-entries",
            halign=Gtk.Align.START,
            visible=False,
        )
        self.append(self._retry)
        self.refresh()

    def set_problems(self, problems: Sequence[SyncProblem]) -> None:
        lines = problem_lines(self.context.document.workflow.id, problems)
        self._problems.set_text("\n".join(lines))
        self._problems.set_visible(bool(lines))
        self._retry.set_visible(bool(lines))

    def refresh(self) -> None:
        workflow = self.context.document.workflow
        settings = desktop_settings(workflow)
        if settings is None:
            return
        entries, _ = desired_entries(
            [*self._others, workflow], EntryFolders.defaults(), data_home() / "icons"
        )
        view = header_for(workflow, entries)
        if view is None:
            return
        self._updating = True
        try:
            self.set_sensitive(not self.context.document.read_only)
            self._sentence.set_text(view.sentence)
            selected = (
                self._kinds.index(settings.kind)
                if settings.kind in self._kinds
                else Gtk.INVALID_LIST_POSITION
            )
            self._kind.set_selected(selected)
            if manager := self._managers.get(settings.file_managers):
                manager.set_active(True)
            self._progress.set_active(settings.show_progress_window)
            self._icon.refresh(settings.icon)
            prefix = (
                "Menu name"
                if workflow.type is WorkflowType.QUICK_ACTION
                else "Launcher name"
            )
            self._name.set_text(
                f"{prefix}: {', '.join(view.names)}" if view.names else ""
            )
            self._name.set_visible(bool(view.names))
            self._notes.set_text("\n".join(view.notes))
            self._notes.set_visible(bool(view.notes))
        finally:
            self._updating = False

    def _kind_changed(self, row: Adw.ComboRow, _property: object) -> None:
        index = row.get_selected()
        if index < len(self._kinds):
            self._save(kind=self._kinds[index])

    def _managers_changed(self, chip: Gtk.ToggleButton, option: str) -> None:
        if chip.get_active():
            self._save(file_managers=option)

    def _progress_changed(self, row: Adw.SwitchRow, _property: object) -> None:
        self._save(show_progress_window=row.get_active())

    def _save(self, **changes: str | bool) -> None:
        if self._updating or self.context.document.read_only:
            return
        workflow = self.context.document.workflow
        settings = desktop_settings(workflow)
        if settings is not None:
            updated = {**asdict(settings), **changes}
            self.context.edit(
                SetTriggerSettings(replace(workflow.trigger, desktop=updated))
            )
