"""The Variables tab of the bottom pane: name, value, Secret switch, reveal toggle, and remove per variable (FR-047, US6.4)."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk  # noqa: E402

from bazzite_scheduler.ui.model.variables import VariableRow, VariablesModel  # noqa: E402


def _entry(label: str) -> Gtk.Entry:
    entry = Gtk.Entry(hexpand=True, valign=Gtk.Align.CENTER)
    # Ctrl+Z is the document's undo (research R9).
    entry.set_enable_undo(False)
    entry.update_property([Gtk.AccessibleProperty.LABEL], [label])
    return entry


class VariableRowWidget(Gtk.ListBoxRow):
    """One variable. The name is committed on Enter or when it loses the focus, the value on every change."""

    def __init__(self, pane: VariablesPane, row: VariableRow) -> None:
        super().__init__(activatable=False, selectable=False)
        self.pane = pane
        self.name = row.name
        self.set_name(f"variable-{row.name}")
        self._updating = True
        name = row.name
        self.name_entry = _entry(f"Name of Variable {name}")
        self.name_entry.set_placeholder_text("Name")
        self.name_entry.set_max_width_chars(20)
        self.value_entry = _entry(f"Value of Variable {name}")
        self.value_entry.set_placeholder_text("Value")
        self.secret = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.secret.update_property([Gtk.AccessibleProperty.LABEL], [f"Secret {name}"])
        secret_box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        secret_box.append(Gtk.Label(label="Secret"))
        secret_box.append(self.secret)
        self.reveal = Gtk.ToggleButton(
            icon_name="view-reveal-symbolic",
            css_classes=["flat"],
            valign=Gtk.Align.CENTER,
        )
        self.reveal.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Show Value of {name}"]
        )
        self.reveal.set_tooltip_text(f"Show Value of {name}")
        self.remove = Gtk.Button(
            icon_name="edit-delete-symbolic",
            css_classes=["flat"],
            valign=Gtk.Align.CENTER,
        )
        self.remove.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Remove Variable {name}"]
        )
        self.remove.set_tooltip_text(f"Remove Variable {name}")
        self.problem = Gtk.Label(
            xalign=0,
            wrap=True,
            visible=False,
            css_classes=["error", "caption"],
            margin_start=12,
            margin_bottom=6,
        )
        line = Gtk.Box(
            spacing=8, margin_top=6, margin_bottom=6, margin_start=12, margin_end=6
        )
        for part in (
            self.name_entry,
            self.value_entry,
            secret_box,
            self.reveal,
            self.remove,
        ):
            line.append(part)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(line)
        box.append(self.problem)
        self.set_child(box)

        self.name_entry.connect("activate", lambda _e: self._rename())
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda _c: self._rename())
        self.name_entry.add_controller(focus)
        self.value_entry.connect("changed", self._value_changed)
        self.secret.connect("notify::active", self._secret_toggled)
        self.reveal.connect("toggled", lambda _b: self._reveal_toggled())
        self.remove.connect("clicked", lambda _b: pane.model.remove(self.name))
        self.update(row)

    def update(self, row: VariableRow) -> None:
        self._updating = True
        try:
            model = self.pane.model
            if (
                row.name not in model.rejected
                and self.name_entry.get_text() != row.name
            ):
                self.name_entry.set_text(row.name)
            value = model.value_of(row.name)
            if self.value_entry.get_text() != value:
                self.value_entry.set_text(value)
            # A secret value shows as dots unless the user asked to see it (US6.4).
            self.value_entry.set_visibility(not row.secret or row.revealed)
            if self.secret.get_active() != row.secret:
                self.secret.set_active(row.secret)
            self.reveal.set_visible(row.secret)
            if self.reveal.get_active() != row.revealed:
                self.reveal.set_active(row.revealed)
            self.problem.set_label(row.problem or "")
            self.problem.set_visible(bool(row.problem))
            (
                self.name_entry.add_css_class
                if row.problem
                else self.name_entry.remove_css_class
            )("error")
        finally:
            self._updating = False

    def _rename(self) -> None:
        text = self.name_entry.get_text()
        if not self._updating and text != self.name:
            self.pane.model.rename(self.name, text)

    def _value_changed(self, entry: Gtk.Entry) -> None:
        if not self._updating:
            self.pane.model.set_value(self.name, entry.get_text())

    def _secret_toggled(self, switch: Gtk.Switch, _pspec: object) -> None:
        if not self._updating:
            self.pane.model.set_secret(self.name, switch.get_active())

    def _reveal_toggled(self) -> None:
        if not self._updating:
            self.pane.model.toggle_reveal(self.name)


class VariablesPane(Gtk.Box):
    def __init__(self, model: VariablesModel) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.set_name("variables-pane")
        self.model = model
        self.list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"]
        )
        self.list.set_name("variables")
        self.list.update_property([Gtk.AccessibleProperty.LABEL], ["Variables"])
        self.empty = Gtk.Label(
            label="No variables yet",
            xalign=0,
            css_classes=["dim-label"],
            margin_start=12,
        )
        self.add_button = Gtk.Button(
            label="Add Variable", halign=Gtk.Align.START, margin_start=12
        )
        self.add_button.set_name("add-variable")
        self.add_button.connect("clicked", lambda _b: self.model.add())
        scrolled = Gtk.ScrolledWindow(
            child=self.list,
            vexpand=True,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            margin_start=12,
            margin_end=12,
        )
        for part in (scrolled, self.empty, self.add_button):
            self.append(part)
        self._rows: dict[str, VariableRowWidget] = {}
        self._order: list[str] = []
        self.refresh()

    def set_editable(self, editable: bool) -> None:
        """A run holds the workflow; its variables cannot change meanwhile."""
        self.list.set_sensitive(editable)
        self.add_button.set_sensitive(editable)

    def refresh(self) -> None:
        rows = self.model.rows
        order = [r.name for r in rows]
        if order != self._order:
            # Names changed (add, remove, rename): rebuild, so every row's accessible names follow.
            while (child := self.list.get_first_child()) is not None:
                self.list.remove(child)
            self._rows = {}
            for row in rows:
                widget = VariableRowWidget(self, row)
                self._rows[row.name] = widget
                self.list.append(widget)
            self._order = order
        else:
            for row in rows:
                self._rows[row.name].update(row)
        self.empty.set_visible(not rows)


__all__ = ["VariablesPane"]
