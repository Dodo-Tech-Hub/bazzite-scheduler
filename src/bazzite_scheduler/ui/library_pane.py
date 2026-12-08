"""The action library sidebar: categories, items, search, and the description (FR-018 to FR-023)."""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, GLib, GObject, Gtk  # noqa: E402

from bazzite_scheduler.ui.canvas import LibraryActionDrag, drag_content  # noqa: E402
from bazzite_scheduler.ui.model.library import (  # noqa: E402
    VARIABLE_ICON,
    LibraryMode,
    LibraryModel,
    icon_for,
)


def _label_row(icon_name: str, text: str) -> Gtk.Box:
    box = Gtk.Box(
        spacing=8, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6
    )
    box.append(Gtk.Image(icon_name=icon_name))
    box.append(Gtk.Label(label=text, xalign=0, ellipsize=3))
    return box


class LibraryPane(Gtk.Box):
    def __init__(
        self,
        model: LibraryModel,
        on_add: Callable[[str], object],
        on_description_expanded: Callable[[bool], None],
        description_expanded: bool = True,
        on_insert_variable: Callable[[str], object] = lambda _token: False,
    ) -> None:
        super().__init__()
        self.set_name("library")
        self.toolbar = Adw.ToolbarView(hexpand=True, vexpand=True)
        self.append(self.toolbar)
        self.model = model
        self._on_add = on_add
        self._on_insert_variable = on_insert_variable
        self._updating = False
        self._shown_items: list[object] | None = None

        self.stack = Adw.ViewStack()
        self.stack.set_name("library-stack")
        # The pages are empty: the stack is the switch, and the columns below show whichever mode the model is in.
        self.stack.add_titled(Gtk.Box(), "actions", "Actions")
        self.stack.add_titled(Gtk.Box(), "variables", "Variables")
        self.stack.connect("notify::visible-child-name", self._mode_switched)
        self.toolbar.add_top_bar(
            Adw.InlineViewSwitcher(
                stack=self.stack,
                margin_top=6,
                margin_start=6,
                margin_end=6,
                halign=Gtk.Align.START,
            )
        )
        self.search = Gtk.SearchEntry(
            placeholder_text="Search actions",
            margin_top=6,
            margin_bottom=6,
            margin_start=6,
            margin_end=6,
        )
        self.search.set_name("library-search")
        self.search.update_property([Gtk.AccessibleProperty.LABEL], ["Search Actions"])
        self.search.connect("search-changed", self._search_changed)
        self.toolbar.add_top_bar(self.search)

        self.categories = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.categories.set_name("library-categories")
        self.categories.update_property([Gtk.AccessibleProperty.LABEL], ["Categories"])
        self.categories.connect("row-selected", self._category_selected)
        for name in model.categories:
            # An icon-only rail: the column is too narrow for the names (they showed as "..."), so the name is the tooltip and the accessible name.
            row = Gtk.ListBoxRow(
                child=Gtk.Image(
                    icon_name=icon_for(name),
                    margin_top=9,
                    margin_bottom=9,
                    margin_start=9,
                    margin_end=9,
                ),
                tooltip_text=name,
            )
            row.update_property([Gtk.AccessibleProperty.LABEL], [name])
            row.category = name
            self.categories.append(row)

        self.items = Gtk.ListBox(
            css_classes=["navigation-sidebar"], activate_on_single_click=False
        )
        self.items.set_name("library-items")
        self.items.update_property([Gtk.AccessibleProperty.LABEL], ["Actions"])
        self.items.connect("row-selected", self._item_selected)
        self.items.connect("row-activated", self._item_activated)
        self.items.set_header_func(self._group_header)
        self.no_results = Adw.StatusPage(icon_name="edit-find-symbolic", vexpand=True)
        self.no_results.set_name("library-no-results")
        self.items_stack = Gtk.Stack()
        self.items_stack.add_named(
            Gtk.ScrolledWindow(child=self.items, hexpand=True, vexpand=True), "items"
        )
        self.items_stack.add_named(self.no_results, "none")

        columns = Gtk.Box(vexpand=True)
        self.category_column = Gtk.Box()
        self.category_column.append(
            Gtk.ScrolledWindow(
                child=self.categories,
                min_content_width=48,
                hscrollbar_policy=Gtk.PolicyType.NEVER,
            )
        )
        self.category_column.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        columns.append(self.category_column)
        columns.append(self.items_stack)

        self.description = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=4,
            margin_top=6,
            margin_bottom=6,
            margin_start=6,
            margin_end=6,
        )
        self.expander = Gtk.Expander(label="Description", expanded=description_expanded)
        self.expander.set_name("library-description")
        self.expander.set_child(
            Gtk.ScrolledWindow(
                child=self.description,
                propagate_natural_height=True,
                max_content_height=220,
                hscrollbar_policy=Gtk.PolicyType.NEVER,
            )
        )
        self.expander.connect(
            "notify::expanded", lambda e, _p: on_description_expanded(e.get_expanded())
        )

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(columns)
        content.append(Gtk.Separator())
        content.append(self.expander)
        self.toolbar.set_content(content)
        model.subscribe(self._model_changed)
        self._model_changed()

    # Model to widgets

    def _model_changed(self) -> None:
        self._updating = True
        try:
            variables = self.model.mode is LibraryMode.VARIABLES
            self.category_column.set_visible(not variables)
            name = "variables" if variables else "actions"
            if self.stack.get_visible_child_name() != name:
                self.stack.set_visible_child_name(name)
            label = "Variables" if variables else "Actions"
            self.search.set_placeholder_text(f"Search {label.lower()}")
            self.search.update_property(
                [Gtk.AccessibleProperty.LABEL], [f"Search {label}"]
            )
            self.items.update_property([Gtk.AccessibleProperty.LABEL], [label])
            if self.search.get_text() != self.model.query:
                self.search.set_text(self.model.query)
            self._sync_categories()
            self._sync_items()
            self._sync_description()
        finally:
            self._updating = False

    def refresh(self) -> None:
        """The workflow's variables changed: show them again in Variables mode."""
        if self.model.mode is LibraryMode.VARIABLES:
            self.model.set_query(self.model.query)

    @staticmethod
    def _group_header(row: Gtk.ListBoxRow, before: Gtk.ListBoxRow | None) -> None:
        group = getattr(row, "group", None)
        if group is not None and (before is None or before.group != group):
            row.set_header(
                Gtk.Label(
                    label=group,
                    xalign=0,
                    css_classes=["heading", "dim-label"],
                    margin_top=6,
                    margin_start=6,
                    margin_bottom=2,
                )
            )
        else:
            row.set_header(None)

    def _sync_categories(self) -> None:
        row = self.categories.get_first_child()
        while row is not None:
            if row.category == self.model.category:
                if self.categories.get_selected_row() is not row:
                    self.categories.select_row(row)
                break
            row = row.get_next_sibling()

    def item_rows(self) -> list[Gtk.ListBoxRow]:
        """The item rows only: a group header is a child of the list too."""
        rows = []
        index = 0
        while (row := self.items.get_row_at_index(index)) is not None:
            rows.append(row)
            index += 1
        return rows

    def _sync_variables(self) -> None:
        items = self.model.variable_items
        shown: list[object] = [
            "variables",
            *[(i.name, i.group, i.secret) for i in items],
        ]
        if shown != self._shown_items:
            self._shown_items = shown
            while (child := self.items.get_first_child()) is not None:
                self.items.remove(child)
            for item in items:
                row = Gtk.ListBoxRow(
                    child=_label_row(
                        "channel-secure-symbolic" if item.secret else VARIABLE_ICON,
                        item.name,
                    )
                )
                row.variable_name = item.name
                row.group = item.group
                row.token = item.token
                row.update_property(
                    [Gtk.AccessibleProperty.LABEL],
                    [f"{item.name}, {item.group.lower()} variable"],
                )
                source = Gtk.DragSource(actions=Gdk.DragAction.COPY)
                # Plain text, so a text setting takes it at the drop point (US6.3).
                source.connect(
                    "prepare",
                    lambda _s, _x, _y, t=item.token: Gdk.ContentProvider.new_for_value(
                        GObject.Value(str, t)
                    ),
                )
                row.add_controller(source)
                self.items.append(row)
        empty = self.model.empty_text
        self.no_results.set_title(empty or "")
        self.items_stack.set_visible_child_name("none" if empty else "items")
        row = next(
            (
                r
                for r in self.item_rows()
                if r.variable_name == self.model.selected_variable
            ),
            None,
        )
        if row is None:
            self.items.unselect_all()
        elif self.items.get_selected_row() is not row:
            self.items.select_row(row)

    def _sync_items(self) -> None:
        if self.model.mode is LibraryMode.VARIABLES:
            self._sync_variables()
            return
        definitions = self.model.items
        ids: list[object] = ["actions", *[d.id for d in definitions]]
        if ids != self._shown_items:
            self._shown_items = ids
            while (child := self.items.get_first_child()) is not None:
                self.items.remove(child)
            for definition in definitions:
                row = Gtk.ListBoxRow(
                    child=_label_row(icon_for(definition.category), definition.name)
                )
                row.group = None
                row.definition_id = definition.id
                source = Gtk.DragSource(actions=Gdk.DragAction.COPY)
                source.connect(
                    "prepare",
                    lambda _s, _x, _y, d=definition.id: drag_content(
                        LibraryActionDrag(d)
                    ),
                )
                row.add_controller(source)
                self.items.append(row)
        empty = self.model.empty_text
        self.no_results.set_title(empty or "")
        self.items_stack.set_visible_child_name("none" if empty else "items")
        selected = self.model.selected
        row = self.items.get_first_child()
        while row is not None and row.definition_id != selected:
            row = row.get_next_sibling()
        if row is None:
            self.items.unselect_all()
        elif self.items.get_selected_row() is not row:
            self.items.select_row(row)

    def _sync_variable_description(self) -> None:
        sections = self.model.variable_description
        if not sections:
            self.description.append(
                Gtk.Label(
                    label="Select a variable to read about it.",
                    xalign=0,
                    css_classes=["dim-label"],
                )
            )
            return
        self.description.append(
            _label_row(VARIABLE_ICON, self.model.selected_variable or "")
        )
        for heading, text in sections:
            self.description.append(
                Gtk.Label(label=heading, xalign=0, css_classes=["heading"])
            )
            self.description.append(
                Gtk.Label(
                    label=text,
                    xalign=0,
                    wrap=True,
                    selectable=True,
                    css_classes=["monospace"] if heading == "Insert as" else [],
                )
            )

    def _sync_description(self) -> None:
        while (child := self.description.get_first_child()) is not None:
            self.description.remove(child)
        if self.model.mode is LibraryMode.VARIABLES:
            self._sync_variable_description()
            return
        selected = self.model.selected
        definition = self.model.registry.get(selected) if selected else None
        if definition is None:
            self.description.append(
                Gtk.Label(
                    label="Select an action to read about it.",
                    xalign=0,
                    css_classes=["dim-label"],
                )
            )
            return
        self.description.append(
            _label_row(icon_for(definition.category), definition.name)
        )
        for heading, text in self.model.description:
            self.description.append(
                Gtk.Label(label=heading, xalign=0, css_classes=["heading"])
            )
            self.description.append(
                Gtk.Label(label=text, xalign=0, wrap=True, selectable=True)
            )

    # Widgets to model

    def _search_changed(self, entry: Gtk.SearchEntry) -> None:
        if not self._updating:
            self.model.set_query(entry.get_text())

    def _category_selected(self, _box: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if (
            row is not None
            and not self._updating
            and row.category != self.model.category
        ):
            self.model.set_category(row.category)
            self.search.set_text("")

    def _item_selected(self, _box: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if self._updating:
            return
        if self.model.mode is LibraryMode.VARIABLES:
            self.model.select_variable(row.variable_name if row else None)
        else:
            self.model.select(row.definition_id if row else None)

    def _item_activated(self, _box: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        if self.model.mode is LibraryMode.VARIABLES:
            # Double-click or Enter puts `${name}` into the text setting that had the focus last (US6.3).
            self._on_insert_variable(row.token)
        else:
            self._on_add(row.definition_id)

    def _mode_switched(self, stack: Adw.ViewStack, _pspec: GObject.ParamSpec) -> None:
        if self._updating:
            return
        name = stack.get_visible_child_name()
        self.model.set_mode(
            LibraryMode.VARIABLES if name == "variables" else LibraryMode.ACTIONS
        )

    def show_action(self, definition_id: str) -> bool:
        """Select the action in its category with its description, and scroll to it (FR-040)."""
        self._updating = True
        try:
            self.search.set_text("")
        finally:
            self._updating = False
        if not self.model.show(definition_id):
            return False
        GLib.idle_add(self._scroll_to_selected)
        return True

    def _scroll_to_selected(self) -> bool:
        row = self.items.get_selected_row()
        scrolled = self.items.get_ancestor(Gtk.ScrolledWindow)
        found = row.compute_bounds(self.items) if row is not None else None
        if scrolled is not None and found is not None and found[0]:
            adjustment = scrolled.get_vadjustment()
            top, height = found[1].get_y(), found[1].get_height()
            if top < adjustment.get_value() or top + height > (
                adjustment.get_value() + adjustment.get_page_size()
            ):
                adjustment.set_value(max(0.0, top - 6))
        return False

    def focus_search(self) -> None:
        self.search.grab_focus()


__all__ = ["LibraryPane"]
