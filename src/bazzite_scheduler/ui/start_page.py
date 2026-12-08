"""The `workflows` navigation page: header bar, search, and the list of stored workflows (FR-001 to FR-005).

Skeleton for now: rows are plain `Adw.ActionRow`s; rename, menus, and polling come with the start view tasks.
"""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import RunRecord  # noqa: E402
from bazzite_scheduler.storage.workflows import StoredWorkflow  # noqa: E402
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


class StartPage(Adw.NavigationPage):
    def __init__(
        self,
        list_workflows: Callable[[], list[StoredWorkflow]],
        active: Callable[[str], str | None],
        latest: Callable[[str], RunRecord | None],
        on_open: Callable[[str], None],
    ) -> None:
        super().__init__(title="Workflows", tag="workflows")
        self.set_name("workflows")
        self._list_workflows = list_workflows
        self._active = active
        self._latest = latest
        self._on_open = on_open
        self._model = StartListModel(type_title, type_status)

        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        new = Gtk.Button(label="New", action_name="app.new")
        import_ = Gtk.Button(label="Import", action_name="app.import")
        header.pack_start(new)
        header.pack_start(import_)
        menu = Gio.Menu()
        menu.append("New Workflow", "app.new")
        menu.append("Import", "app.import")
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

        self.search_entry = Gtk.SearchEntry(placeholder_text="Search workflows")
        self.search_entry.set_name("workflow-search")
        self.search_entry.connect("search-changed", lambda _: self.refresh())
        search_bar = Gtk.SearchBar(child=self.search_entry)
        search_bar.set_key_capture_widget(self)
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

    def refresh(self) -> None:
        """Rebuild the rows from the store and the filter."""
        query = self.search_entry.get_text()
        rows = self._model.rows(
            self._list_workflows(), self._active, self._latest, query
        )
        while (child := self.list_box.get_first_child()) is not None:
            self.list_box.remove(child)
        for row in rows:
            widget = Adw.ActionRow(
                title=GLib.markup_escape_text(row.name),
                subtitle=GLib.markup_escape_text(
                    row.error
                    or " · ".join(
                        p
                        for p in (
                            row.type_title,
                            RESULT_TEXT[row.last_result],
                            row.type_status,
                            "Needs review" if row.needs_review else None,
                        )
                        if p
                    )
                ),
                activatable=row.error is None,
            )
            widget.set_name(f"row-{row.workflow_id}")
            widget.workflow_id = row.workflow_id
            widget.update_property([Gtk.AccessibleProperty.LABEL], [row_label(row)])
            self.list_box.append(widget)
        if rows or query:
            self.stack.set_visible_child_name("list")
        else:
            self.stack.set_visible_child_name("empty")

    def _activated(self, _box: Gtk.ListBox, row: Adw.ActionRow) -> None:
        self._on_open(row.workflow_id)
