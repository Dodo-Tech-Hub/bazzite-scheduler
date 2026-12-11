"""The `workflows` navigation page: header bar, search, and the list of stored workflows (FR-001 to FR-005).

Rows rename in place and carry the `row.*` menu; the window does the work behind the callbacks.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GObject, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import RunRecord, Workflow, WorkflowType  # noqa: E402
from bazzite_scheduler.storage.workflows import StoredWorkflow  # noqa: E402
from bazzite_scheduler.triggers.unit_sync import WorkflowStatus  # noqa: E402
from bazzite_scheduler.ui.model.folder_header import state_text as folder_state_text  # noqa: E402
from bazzite_scheduler.ui.model.schedule_status import schedule_status_text  # noqa: E402
from bazzite_scheduler.ui.model.start_list import (  # noqa: E402
    StartListModel,
    StartRow,
    StartRowResult,
)
from bazzite_scheduler.ui.types import type_status, type_title  # noqa: E402

RESULT_TEXT = {
    StartRowResult.SUCCEEDED: "Succeeded",
    StartRowResult.FAILED: "Failed",
    StartRowResult.STOPPED: "Stopped",
    StartRowResult.SKIPPED: "Skipped",
    StartRowResult.NEVER_RUN: "Never run",
    StartRowResult.RUNNING: "Running",
}


def row_label(row: StartRow) -> str:
    """The accessible name of a workflow row (contracts/ui-map.md)."""
    if row.error:
        return f"{row.name}, Cannot open: {row.error}"
    parts = [row.name, row.type_title, RESULT_TEXT[row.last_result]]
    if row.needs_review:
        parts.append("Needs review")
    return ", ".join(parts)


@dataclass(frozen=True)
class RowCallbacks:
    """What a row can ask the window to do."""

    open: Callable[[str], None]
    rename: Callable[[str, str], None]
    export: Callable[[str], None]
    delete: Callable[[str], None]
    edit_schedule: Callable[[str], None] = lambda _id: None
    toggle_schedule: Callable[[str, bool], None] = lambda _id, _enable: None
    stop: Callable[[str], None] = lambda _id: None


class WorkflowRow(Gtk.ListBoxRow):
    """One workflow: name (editable in place), a description line, and the row menu with `row.*` actions."""

    def __init__(self, row: StartRow, callbacks: RowCallbacks) -> None:
        broken = row.error is not None
        super().__init__(activatable=not broken)
        self.workflow_id = row.workflow_id
        self.start_row = row
        self._callbacks = callbacks
        self._saved_name = row.name
        self.set_name(f"row-{row.workflow_id}")
        self.update_property([Gtk.AccessibleProperty.LABEL], [row_label(row)])
        box = Gtk.Box(
            spacing=12, margin_top=8, margin_bottom=8, margin_start=12, margin_end=8
        )
        box.append(
            Gtk.Image(icon_name="emblem-system-symbolic", valign=Gtk.Align.CENTER)
        )
        texts = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER
        )
        self.name_label = Gtk.EditableLabel(
            text=row.name, editable=not broken, halign=Gtk.Align.START
        )
        self.name_label.add_css_class("heading")
        self.name_label.connect("notify::editing", self._editing_changed)
        subtitle = row.error or " · ".join(
            p
            for p in (
                row.type_title,
                RESULT_TEXT[row.last_result] if row.schedule_enabled is None else None,
                row.type_status,
                "Needs review"
                if row.needs_review and row.schedule_enabled is None
                else None,
            )
            if p
        )
        texts.append(self.name_label)
        texts.append(
            Gtk.Label(
                label=subtitle,
                xalign=0,
                wrap=True,
                css_classes=["dim-label", "caption"],
            )
        )
        box.append(texts)
        group = Gio.SimpleActionGroup()
        for name, call, enabled in (
            ("open", lambda: callbacks.open(self.workflow_id), not broken),
            ("rename", self.name_label.start_editing, not broken),
            ("export", lambda: callbacks.export(self.workflow_id), True),
            ("delete", lambda: callbacks.delete(self.workflow_id), True),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_a, call=call: call())
            action.set_enabled(enabled)
            group.add_action(action)
        self.actions = group
        self.insert_action_group("row", group)
        menu = Gio.Menu()
        for label, name in (
            ("Open", "open"),
            ("Rename", "rename"),
            ("Export", "export"),
            ("Delete", "delete"),
        ):
            menu.append(label, f"row.{name}")
        if row.schedule_enabled is not None:
            self._menu_action(
                menu, "edit-schedule", "Edit Schedule", callbacks.edit_schedule
            )
            if not row.needs_review:
                label = "Pause Schedule" if row.schedule_enabled else "Resume Schedule"
                self._menu_action(
                    menu,
                    "toggle-schedule",
                    label,
                    lambda workflow_id: callbacks.toggle_schedule(
                        workflow_id, not row.schedule_enabled
                    ),
                )
            if row.last_result is StartRowResult.RUNNING:
                self._menu_action(menu, "stop", "Stop", callbacks.stop)
        self.menu_button = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            menu_model=menu,
            valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )
        self.menu_button.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Workflow Menu for {row.name}"]
        )
        box.append(self.menu_button)
        self.set_child(box)

    def _menu_action(
        self, menu: Gio.Menu, name: str, label: str, call: Callable[[str], None]
    ) -> None:
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", lambda *_: call(self.workflow_id))
        self.actions.add_action(action)
        menu.append(label, f"row.{name}")

    @property
    def editing(self) -> bool:
        return bool(self.name_label.get_editing())

    def _editing_changed(self, label: Gtk.EditableLabel, _pspec: object) -> None:
        if label.get_editing():
            return
        text = label.get_text()
        if text != self._saved_name:
            self._callbacks.rename(self.workflow_id, text)

    def activate_row(self, name: str) -> None:
        """Run the `row.<name>` action (for keyboard shortcuts and tests)."""
        self.activate_action(f"row.{name}", None)


class StartPage(Adw.NavigationPage):
    def __init__(
        self,
        list_workflows: Callable[[], list[StoredWorkflow]],
        active: Callable[[str], str | None],
        latest: Callable[[str], RunRecord | None],
        callbacks: RowCallbacks,
    ) -> None:
        super().__init__(title="Workflows", tag="workflows")
        self.set_name("workflows")
        self._list_workflows = list_workflows
        self._active = active
        self._latest = latest
        self._callbacks = callbacks
        self._shown: list[StartRow] | None = None
        self._schedule_statuses: dict[str, WorkflowStatus] = {}
        self._model = StartListModel(type_title, self._type_status)

        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        new = Gtk.Button(label="New", action_name="app.new")
        import_ = Gtk.Button(label="Import", action_name="app.import")
        header.pack_start(new)
        header.pack_start(import_)
        menu = Gio.Menu()
        menu.append("New Workflow", "app.new")
        menu.append("Import", "app.import")
        menu.append("Repair Schedules", "app.repair-schedules")
        menu.append("Remove All Schedules", "app.remove-all-schedules")
        menu.append("Preferences", "app.preferences")
        menu.append("Keyboard Shortcuts", "app.shortcuts")
        menu.append("About Bazzite Scheduler", "app.about")
        main_menu = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu)
        main_menu.update_property([Gtk.AccessibleProperty.LABEL], ["Main Menu"])
        header.pack_end(main_menu)
        self.search_toggle = Gtk.ToggleButton(icon_name="system-search-symbolic")
        self.search_toggle.update_property(
            [Gtk.AccessibleProperty.LABEL], ["Search Workflows"]
        )
        header.pack_end(self.search_toggle)
        view.add_top_bar(header)
        self.repair = Adw.Banner(
            title="Some schedules need repair",
            button_label="Repair Schedules",
            action_name="app.repair-schedules",
        )
        self.repair.set_name("schedule-repair-banner")
        view.add_top_bar(self.repair)

        self.search_entry = Gtk.SearchEntry(placeholder_text="Search workflows")
        self.search_entry.set_name("workflow-search")
        self.search_entry.connect("search-changed", lambda _: self.refresh(True))
        search_bar = Gtk.SearchBar(child=self.search_entry)
        search_bar.set_key_capture_widget(self)
        self.search_bar = search_bar
        self.search_toggle.bind_property(
            "active",
            search_bar,
            "search-mode-enabled",
            GObject.BindingFlags.BIDIRECTIONAL,
        )
        view.add_top_bar(search_bar)

        self.stack = Gtk.Stack()
        empty = Adw.StatusPage(
            title="No Workflows Yet",
            description="Create a workflow or import one to get started.",
            icon_name="view-list-symbolic",
        )
        empty.set_name("workflows-empty")
        buttons = Gtk.Box(
            spacing=12, halign=Gtk.Align.CENTER, orientation=Gtk.Orientation.HORIZONTAL
        )
        buttons.append(
            Gtk.Button(
                label="New Workflow",
                action_name="app.new",
                css_classes=["suggested-action", "pill"],
            )
        )
        buttons.append(
            Gtk.Button(label="Import", action_name="app.import", css_classes=["pill"])
        )
        empty.set_child(buttons)
        self.stack.add_named(empty, "empty")
        self.list_box = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"]
        )
        self.list_box.set_name("workflow-list")
        self.list_box.connect("row-activated", self._activated)
        clamp = Adw.Clamp(
            child=self.list_box, margin_top=12, margin_bottom=12, maximum_size=720
        )
        self.stack.add_named(Gtk.ScrolledWindow(child=clamp, vexpand=True), "list")
        view.set_content(self.stack)
        self.set_child(view)
        self.refresh()

    def _type_status(self, workflow: Workflow) -> str | None:
        description = type_status(workflow)
        if workflow.type is WorkflowType.FOLDER_ACTION:
            return folder_state_text(workflow, self._schedule_statuses.get(workflow.id))
        if workflow.type not in {WorkflowType.SCHEDULED, WorkflowType.EVENT}:
            return description
        state = schedule_status_text(
            workflow,
            self._schedule_statuses.get(workflow.id),
            self._latest(workflow.id),
        )
        return f"{description}\n{state}" if description else state

    def set_schedule_status(
        self, rows: Sequence[WorkflowStatus], needs_repair: bool
    ) -> None:
        self._schedule_statuses = {row.workflow_id: row for row in rows}
        self.repair.set_revealed(needs_repair)
        self.refresh()

    def refresh(self, force: bool = False) -> None:
        """Rebuild the rows from the store and the filter; unchanged rows are left alone, so a rename in progress survives the poller."""
        query = self.search_entry.get_text()
        rows = self._model.rows(
            self._list_workflows(), self._active, self._latest, query
        )
        if not force and rows == self._shown:
            return
        if any(isinstance(c, WorkflowRow) and c.editing for c in self._row_widgets()):
            return
        self._shown = rows
        while (child := self.list_box.get_first_child()) is not None:
            self.list_box.remove(child)
        for row in rows:
            self.list_box.append(WorkflowRow(row, self._callbacks))
        if rows or query:
            self.stack.set_visible_child_name("list")
        else:
            self.stack.set_visible_child_name("empty")

    def _row_widgets(self) -> list[Gtk.Widget]:
        out = []
        child = self.list_box.get_first_child()
        while child is not None:
            out.append(child)
            child = child.get_next_sibling()
        return out

    def row_for(self, workflow_id: str) -> WorkflowRow | None:
        for child in self._row_widgets():
            if isinstance(child, WorkflowRow) and child.workflow_id == workflow_id:
                return child
        return None

    def _activated(self, _box: Gtk.ListBox, row: WorkflowRow) -> None:
        if row.start_row.error is None:
            self._callbacks.open(row.workflow_id)
