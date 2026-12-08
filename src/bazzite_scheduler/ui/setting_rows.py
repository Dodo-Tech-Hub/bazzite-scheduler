"""One `Adw` row per setting field, built from the 001 settings schema (FR-031, contracts/ui-map.md Setting controls).

Rows know nothing about documents: they read and write through `RowContext` callbacks, so the Show when run dialog can reuse them.
"""

import threading
import weakref
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from bazzite_scheduler.actions.apps import InstalledApp, installed_apps  # noqa: E402
from bazzite_scheduler.actions.file_rules import TESTS  # noqa: E402
from bazzite_scheduler.engine.contract import SettingField  # noqa: E402
from bazzite_scheduler.engine.model import SettingValue  # noqa: E402
from bazzite_scheduler.engine.variables import BUILTINS  # noqa: E402
from bazzite_scheduler.ui.model.settings_form import (  # noqa: E402
    PROPERTIES,
    RULE_KINDS,
    ControlKind,
    RuleParts,
    control_for,
    has_insert_variable,
    join_rule,
    split_rule,
    with_property,
)

# The tests of a rule, as people read them.
PROPERTY_LABELS = {
    "name": "Name",
    "extension": "Extension",
    "kind": "Kind",
    "size": "Size",
    "modified": "Days since modified",
}
TEST_LABELS = {
    "contains": "contains",
    "not_contains": "does not contain",
    "starts_with": "starts with",
    "ends_with": "ends with",
    "is": "is",
    "is_not": "is not",
    "more_than": "is more than",
    "less_than": "is less than",
}
MAX_BOUND = float(2**31)


@dataclass(frozen=True)
class RowContext:
    """What a row needs from its surroundings."""

    get: Callable[[], SettingValue]
    set: Callable[[SettingValue, bool], None]  # value, merge into one undo step
    end_merge: Callable[[], None]
    variables: Callable[[], Sequence[str]]
    workflows: Callable[
        [], Sequence[tuple[str, str]]
    ]  # (id, name) of the other saved workflows


def variable_token(name: str) -> str:
    """The text that stands for a variable inside a setting."""
    return f"${{{name}}}"


class InsertTarget:
    """A text control that can take `${name}` at its cursor; remembered when it gets the focus (US6.3)."""

    def __init__(
        self, widget: Gtk.Widget, insert: Callable[[Gtk.Widget, str], None]
    ) -> None:
        self._widget = weakref.ref(widget)
        self._insert = insert

    def insert(self, text: str) -> bool:
        widget = self._widget()
        if widget is None or not widget.get_mapped() or not widget.is_sensitive():
            return False
        self._insert(widget, text)
        return True


# ponytail: one remembered target for the whole app, enough while one editor window shows at a time; make it per window when a second editor can be open.
_last_target: weakref.ref[InsertTarget] | None = None


def _insert_in_editable(widget: Gtk.Widget, text: str) -> None:
    position = widget.get_position()
    widget.set_position(widget.insert_text(text, position))


def _insert_variable_in(editable: Gtk.Widget, name: str) -> None:
    _insert_in_editable(editable, variable_token(name))


def _insert_in_buffer(widget: Gtk.Widget, text: str) -> None:
    widget.get_buffer().insert_at_cursor(text, -1)


def remember_focus(
    widget: Gtk.Widget, insert: Callable[[Gtk.Widget, str], None]
) -> InsertTarget:
    """Make `widget` the target of "insert into the last focused text setting" whenever it gets the focus."""
    target = InsertTarget(widget, insert)
    # The widget keeps its target alive; the module only holds a weak reference.
    widget._insert_target = target
    focus = Gtk.EventControllerFocus()

    def entered(_controller: Gtk.EventControllerFocus) -> None:
        global _last_target
        _last_target = weakref.ref(target)

    focus.connect("enter", entered)
    widget.add_controller(focus)
    return target


def insert_into_last_focused(text: str) -> bool:
    """Insert `text` into the text setting that had the focus last; False when there is none to take it."""
    target = _last_target() if _last_target is not None else None
    return target.insert(text) if target is not None else False


class InsertVariableButton(Gtk.MenuButton):
    """Insert Variable: a popover with a search field and the workflow's variables, then the built-in ones (FR-032)."""

    def __init__(
        self,
        label: str,
        names: Callable[[], Sequence[str]],
        pick: Callable[[str], None],
    ) -> None:
        super().__init__(
            icon_name="insert-text-symbolic",
            valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )
        self._names = names
        self._pick = pick
        self.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Insert Variable into {label}"]
        )
        self.set_tooltip_text("Insert Variable")
        self.search = Gtk.SearchEntry(placeholder_text="Search variables")
        self.list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"]
        )
        self.list.set_filter_func(self._matches)
        self.list.connect("row-activated", lambda _l, row: self.pick(row.variable))
        self.search.connect("search-changed", lambda _s: self.list.invalidate_filter())
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
            margin_top=6,
            margin_bottom=6,
            margin_start=6,
            margin_end=6,
        )
        box.append(self.search)
        box.append(
            Gtk.ScrolledWindow(
                child=self.list, min_content_height=200, min_content_width=260
            )
        )
        self.popover = Gtk.Popover(child=box)
        self.set_popover(self.popover)
        self.popover.connect("show", lambda _p: self.refill())

    def _matches(self, row: Gtk.ListBoxRow) -> bool:
        needle = self.search.get_text().strip().casefold()
        return not needle or needle in row.variable.casefold()

    def refill(self) -> None:
        """List the workflow's variables, then the built-in ones; called each time the popover opens."""
        while (child := self.list.get_first_child()) is not None:
            self.list.remove(child)
        workflow = list(self._names())
        for name, group in (
            *((n, "Workflow") for n in workflow),
            *((n, "Built-in") for n in BUILTINS if n not in workflow),
        ):
            row = Adw.ActionRow(
                title=name, subtitle=group, use_markup=False, activatable=True
            )
            row.variable = name
            self.list.append(row)
        self.search.set_text("")

    def pick(self, name: str) -> None:
        self.popover.popdown()
        self._pick(name)


def _escaped(row: Any) -> None:
    if hasattr(row, "set_use_markup"):
        row.set_use_markup(False)


def _as_list(value: SettingValue) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else []


def _remove_button(label: str, handler: Callable[[], None]) -> Gtk.Button:
    button = Gtk.Button(
        icon_name="list-remove-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"]
    )
    button.update_property([Gtk.AccessibleProperty.LABEL], [label])
    button.connect("clicked", lambda _b: handler())
    return button


class SettingRow:
    """Common frame: the row itself, a help line when the row has no subtitle, and the problem text."""

    kind = ControlKind.ENTRY

    def __init__(self, field: SettingField, ctx: RowContext, row: Gtk.Widget) -> None:
        self.field = field
        self.ctx = ctx
        self.row = row
        self._updating = False
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.widget.set_name(f"setting-{field.key}")
        # Adw rows only live in a list box; each setting gets its own boxed list so help and problem text can sit below it.
        self.rows_list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"]
        )
        self.rows_list.append(row)
        self.widget.append(self.rows_list)
        self.help_text = " · ".join(p for p in (field.help, field.unit) if p)
        self._help_label: Gtk.Label | None = None
        if hasattr(row, "set_subtitle"):
            _escaped(row)
            row.set_subtitle(self.help_text)
        elif self.help_text:
            self._help_label = Gtk.Label(
                label=self.help_text,
                xalign=0,
                wrap=True,
                css_classes=["dim-label", "caption"],
                margin_start=12,
                margin_end=12,
            )
            self.widget.append(self._help_label)
        self.error_label = Gtk.Label(
            xalign=0,
            wrap=True,
            visible=False,
            css_classes=["error", "caption"],
            margin_start=12,
            margin_end=12,
        )
        self.widget.append(self.error_label)
        self.problem: str | None = None
        # The validation message is announced when the focus leaves the row (FR-068).
        leave = Gtk.EventControllerFocus()
        leave.connect("leave", lambda _c: self._announce_problem())
        self.widget.add_controller(leave)

    @property
    def help_shown(self) -> str:
        """The help text as shown (subtitle or caption label)."""
        if self._help_label is not None:
            return str(self._help_label.get_label())
        return str(self.row.get_subtitle()) if hasattr(self.row, "get_subtitle") else ""

    def refresh(self) -> None:
        """Show the document's value without writing it back."""
        self._updating = True
        try:
            self._load(self.ctx.get())
        finally:
            self._updating = False

    def _load(self, value: SettingValue) -> None:
        raise NotImplementedError

    def commit(self, value: SettingValue, text_like: bool = False) -> None:
        if not self._updating:
            self.ctx.set(value, text_like)

    def _announce_problem(self) -> None:
        # A secret's message is never read out, in case it quotes the value.
        announce = getattr(self.widget.get_root(), "announce", None)
        if self.problem and announce is not None and not self.field.secret:
            announce(f"{self.field.label}: {self.problem}")

    def set_problem(self, text: str | None) -> None:
        self.problem = text or None
        if text:
            self.row.add_css_class("error")
            self.error_label.set_label(text)
            self.error_label.set_visible(True)
        else:
            self.row.remove_css_class("error")
            self.error_label.set_visible(False)

    def set_editable(self, editable: bool) -> None:
        self.widget.set_sensitive(editable)

    def _end_merge_on_leave(self, widget: Gtk.Widget) -> None:
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda _c: self.ctx.end_merge())
        widget.add_controller(focus)


class EntrySettingRow(SettingRow):
    """TEXT, secret TEXT, COMMAND, FILE and FOLDER."""

    def __init__(self, field: SettingField, ctx: RowContext, kind: ControlKind) -> None:
        row = (
            Adw.PasswordEntryRow(title=field.label)
            if kind is ControlKind.PASSWORD_ENTRY
            else Adw.EntryRow(title=field.label)
        )
        # Ctrl+Z is the document's undo (research R9).
        row.get_delegate().set_enable_undo(False)
        if kind is ControlKind.COMMAND:
            row.add_css_class("monospace")
        super().__init__(field, ctx, row)
        self.kind = kind
        row.connect("changed", lambda r: self.commit(r.get_text(), True))
        self._end_merge_on_leave(row)
        if kind is not ControlKind.PASSWORD_ENTRY and has_insert_variable(field):
            remember_focus(row, _insert_in_editable)
            self.insert_button = InsertVariableButton(
                field.label,
                ctx.variables,
                lambda name: _insert_in_editable(row, variable_token(name)),
            )
            row.add_suffix(self.insert_button)
        if kind in (ControlKind.FILE, ControlKind.FOLDER):
            choose = Gtk.Button(label="Choose…", valign=Gtk.Align.CENTER)
            choose.update_property(
                [Gtk.AccessibleProperty.LABEL], [f"Choose {field.label}"]
            )
            choose.connect("clicked", lambda _b: self._choose())
            row.add_suffix(choose)
            self.choose_button = choose

    def _load(self, value: SettingValue) -> None:
        text = str(value)
        if self.row.get_text() != text:
            self.row.set_text(text)

    def _choose(self) -> None:
        dialog = Gtk.FileDialog()
        parent = self.widget.get_root()
        window = parent if isinstance(parent, Gtk.Window) else None

        def done(source: Gtk.FileDialog, result: Any) -> None:
            try:
                chosen = (
                    source.select_folder_finish(result)
                    if self.kind is ControlKind.FOLDER
                    else source.open_finish(result)
                )
            except GLib.Error:
                return
            path = chosen.get_path()
            if path:
                self.row.set_text(path)

        if self.kind is ControlKind.FOLDER:
            dialog.select_folder(window, None, done)
        else:
            dialog.open(window, None, done)


class TextViewSettingRow(SettingRow):
    """MULTILINE_TEXT and SCRIPT: a framed text view under the label."""

    def __init__(self, field: SettingField, ctx: RowContext, kind: ControlKind) -> None:
        row = Adw.PreferencesRow(activatable=False, title=field.label)
        row.set_use_markup(False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(12 if side in ("start", "end") else 8)
        label = Gtk.Label(
            label=field.label, xalign=0, hexpand=True, css_classes=["heading"]
        )
        header = Gtk.Box(spacing=6)
        header.append(label)
        self.view = Gtk.TextView(
            wrap_mode=Gtk.WrapMode.WORD_CHAR,
            monospace=kind is ControlKind.SCRIPT,
            top_margin=6,
            bottom_margin=6,
            left_margin=8,
            right_margin=8,
        )
        self.view.get_buffer().set_enable_undo(False)
        self.view.update_property([Gtk.AccessibleProperty.LABEL], [field.label])
        scrolled = Gtk.ScrolledWindow(
            child=self.view, min_content_height=90, has_frame=True
        )
        box.append(header)
        box.append(scrolled)
        row.set_child(box)
        super().__init__(field, ctx, row)
        self.view.get_buffer().connect(
            "changed", lambda b: self.commit(self._text(b), True)
        )
        self._end_merge_on_leave(self.view)
        self.insert_button: InsertVariableButton | None = None
        if kind is ControlKind.MULTILINE and has_insert_variable(field):
            remember_focus(self.view, _insert_in_buffer)
            self.insert_button = InsertVariableButton(
                field.label,
                ctx.variables,
                lambda name: _insert_in_buffer(self.view, variable_token(name)),
            )
            header.append(self.insert_button)

    @staticmethod
    def _text(buffer: Gtk.TextBuffer) -> str:
        return str(
            buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
        )

    def _load(self, value: SettingValue) -> None:
        buffer = self.view.get_buffer()
        if self._text(buffer) != str(value):
            buffer.set_text(str(value))


class NumberSettingRow(SettingRow):
    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        low = field.minimum if field.minimum is not None else -MAX_BOUND
        high = field.maximum if field.maximum is not None else MAX_BOUND
        row = Adw.SpinRow(
            title=field.label,
            adjustment=Gtk.Adjustment(
                lower=low, upper=high, step_increment=1, page_increment=10
            ),
            digits=0 if field.integer else 2,
            numeric=True,
        )
        super().__init__(field, ctx, row)
        row.connect("notify::value", lambda r, _p: self._changed(r.get_value()))

    def _changed(self, value: float) -> None:
        self.commit(round(value) if self.field.integer else float(value))

    def _load(self, value: SettingValue) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return
        if self.row.get_value() != float(value):
            self.row.set_value(float(value))


class SwitchSettingRow(SettingRow):
    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        row = Adw.SwitchRow(title=field.label)
        super().__init__(field, ctx, row)
        row.connect("notify::active", lambda r, _p: self.commit(r.get_active()))

    def _load(self, value: SettingValue) -> None:
        if self.row.get_active() != bool(value):
            self.row.set_active(bool(value))


class ToggleSettingRow(SettingRow):
    """CHOICE with 2 to 5 options: toggles in the row, no dropdown (constitution)."""

    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        row = Adw.ActionRow(title=field.label)
        self.group = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
        for option in field.options:
            self.group.add(Adw.Toggle(label=option.label, name=option.value))
        row.add_suffix(self.group)
        super().__init__(field, ctx, row)
        self.group.connect(
            "notify::active-name",
            lambda g, _p: self._toggled(g.get_active_name()),
        )

    def _toggled(self, name: str | None) -> None:
        if name:
            self.commit(name)

    def _load(self, value: SettingValue) -> None:
        if self.group.get_active_name() != str(value):
            self.group.set_active_name(str(value))


class DropdownSettingRow(SettingRow):
    """CHOICE with 6 or more options, VARIABLE, and WORKFLOW: an `Adw.ComboRow` over (value, label) pairs."""

    def __init__(
        self,
        field: SettingField,
        ctx: RowContext,
        choices: Callable[[], Sequence[tuple[str, str]]],
        empty_text: str = "",
    ) -> None:
        row = Adw.ComboRow(title=field.label)
        super().__init__(field, ctx, row)
        self._choices = choices
        self._empty_text = empty_text
        self._values: list[str] | None = None
        self._pairs: list[tuple[str, str]] | None = None
        row.connect("notify::selected", lambda r, _p: self._selected(r.get_selected()))

    def _selected(self, index: int) -> None:
        if self._values is not None and 0 <= index < len(self._values):
            self.commit(self._values[index])

    def _load(self, value: SettingValue) -> None:
        pairs = list(self._choices())
        if pairs != self._pairs:
            self._pairs = pairs
            self._values = [v for v, _ in pairs]
            labels = [name for _, name in pairs] or [self._empty_text]
            self.row.set_model(Gtk.StringList.new(labels))
            self.row.set_sensitive(bool(pairs))
        text = str(value)
        values = self._values or []
        index = values.index(text) if text in values else Gtk.INVALID_LIST_POSITION
        if self.row.get_selected() != index:
            self.row.set_selected(index)


class ListSettingRow(SettingRow):
    """Shared frame of the list rows: an expander whose children are rebuilt when the list changes."""

    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        row = Adw.ExpanderRow(title=field.label)
        super().__init__(field, ctx, row)
        self._children: list[Gtk.Widget] = []

    def _clear(self) -> None:
        for child in self._children:
            self.row.remove(child)
        self._children = []

    def _add(self, child: Gtk.Widget) -> None:
        self.row.add_row(child)
        self._children.append(child)

    def _add_button_row(self, title: str, handler: Callable[[], None]) -> None:
        button = Adw.ActionRow(title=title, activatable=True)
        button.add_prefix(Gtk.Image(icon_name="list-add-symbolic"))
        button.connect("activated", lambda _r: handler())
        self._add(button)

    def _current(self) -> list[str]:
        return _as_list(self.ctx.get())


class PathListSettingRow(ListSettingRow):
    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        super().__init__(field, ctx)
        self._shown: list[str] | None = None

    def _load(self, value: SettingValue) -> None:
        paths = _as_list(value)
        if paths == self._shown:
            return
        self._shown = paths
        self._clear()
        for path in paths:
            row = Adw.ActionRow(title=path, use_markup=False, title_lines=1)
            row.add_suffix(
                _remove_button(f"Remove {path}", partial(self._remove, path))
            )
            self._add(row)
        self._add_button_row("Add Files…", lambda: self._add_paths(False))
        self._add_button_row("Add Folders…", lambda: self._add_paths(True))
        if has_insert_variable(self.field):
            # A path in the list is not editable text, so a variable joins it as a new entry.
            row = Adw.ActionRow(title="Add Variable…")
            row.add_prefix(Gtk.Image(icon_name="insert-text-symbolic"))
            self._add_variable_button = InsertVariableButton(
                self.field.label,
                self.ctx.variables,
                lambda name: self.commit([*self._current(), variable_token(name)]),
            )
            row.add_suffix(self._add_variable_button)
            self._add(row)

    def _remove(self, path: str) -> None:
        paths = self._current()
        if path in paths:
            paths.remove(path)
            self.commit(paths)

    def _add_paths(self, folders: bool) -> None:
        dialog = Gtk.FileDialog()
        parent = self.widget.get_root()
        window = parent if isinstance(parent, Gtk.Window) else None

        def done(source: Gtk.FileDialog, result: Any) -> None:
            try:
                files = (
                    source.select_multiple_folders_finish(result)
                    if folders
                    else source.open_multiple_finish(result)
                )
            except GLib.Error:
                return
            added = [f.get_path() for f in files if f.get_path()]
            self.commit([*self._current(), *added])

        if folders:
            dialog.select_multiple_folders(window, None, done)
        else:
            dialog.open_multiple(window, None, done)


class TextListSettingRow(ListSettingRow):
    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        super().__init__(field, ctx)
        self._entries: list[Adw.EntryRow] = []

    def _load(self, value: SettingValue) -> None:
        values = _as_list(value)
        if values == [e.get_text() for e in self._entries] and self._children:
            return
        self._clear()
        self._entries = []
        for index, text in enumerate(values):
            self._add_entry(index, text)
        self._add_button_row("Add Entry", self._add_entry_value)

    def _add_entry(self, index: int, text: str) -> None:
        entry = Adw.EntryRow(title=f"{self.field.label} {index + 1}")
        entry.get_delegate().set_enable_undo(False)
        entry.set_text(text)
        entry.connect("changed", lambda e, i=index: self._edited(i, e.get_text()))
        self._end_merge_on_leave(entry)
        if has_insert_variable(self.field):
            remember_focus(entry, _insert_in_editable)
            entry.add_suffix(
                InsertVariableButton(
                    f"{self.field.label} {index + 1}",
                    self.ctx.variables,
                    partial(_insert_variable_in, entry),
                )
            )
        entry.add_suffix(
            _remove_button(
                f"Remove {self.field.label} {index + 1}",
                partial(self._remove, index),
            )
        )
        self._entries.append(entry)
        self._add(entry)

    def _edited(self, index: int, text: str) -> None:
        if self._updating:
            return
        values = self._current()
        if index < len(values) and values[index] != text:
            values[index] = text
            self.commit(values, True)

    def _remove(self, index: int) -> None:
        values = self._current()
        if index < len(values):
            del values[index]
            self.commit(values)

    def _add_entry_value(self) -> None:
        self.commit([*self._current(), ""])


class FileRulesSettingRow(ListSettingRow):
    """Filter Files rules: property, condition, value, and remove per rule, then Add Rule (analysis A8)."""

    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        super().__init__(field, ctx)
        self._texts: list[str] | None = None

    def _load(self, value: SettingValue) -> None:
        rules = _as_list(value)
        if rules == self._texts:
            return
        self._texts = list(rules)
        self._clear()
        for index, text in enumerate(rules):
            self._add(self._rule_row(index, text))
        self._add_button_row("Add Rule", self._add_rule)

    def _rule_row(self, index: int, text: str) -> Adw.PreferencesRow:
        parts = split_rule(text)
        row = Adw.PreferencesRow(activatable=False, title=f"Rule {index + 1}")
        box = Gtk.Box(
            spacing=6, margin_top=6, margin_bottom=6, margin_start=12, margin_end=12
        )
        props = Gtk.DropDown.new_from_strings([PROPERTY_LABELS[p] for p in PROPERTIES])
        props.set_selected(PROPERTIES.index(parts.prop))
        props.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Property of rule {index + 1}"]
        )
        tests = TESTS[parts.prop]
        qualifier = Gtk.DropDown.new_from_strings([TEST_LABELS[t] for t in tests])
        qualifier.set_selected(tests.index(parts.test) if parts.test in tests else 0)
        qualifier.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Condition of rule {index + 1}"]
        )
        value_widget: Gtk.Widget
        if parts.prop == "kind":
            kinds = Gtk.DropDown.new_from_strings(list(RULE_KINDS))
            kinds.set_selected(
                RULE_KINDS.index(parts.value) if parts.value in RULE_KINDS else 0
            )
            kinds.connect(
                "notify::selected",
                lambda d, _p: self._set_rule(
                    index,
                    RuleParts(parts.prop, parts.test, RULE_KINDS[d.get_selected()]),
                ),
            )
            value_widget = kinds
        else:
            entry = Gtk.Entry(text=parts.value, hexpand=True)
            entry.set_enable_undo(False)
            entry.update_property(
                [Gtk.AccessibleProperty.LABEL], [f"Value of rule {index + 1}"]
            )
            entry.connect("changed", lambda e: self._edited_value(index, e.get_text()))
            self._end_merge_on_leave(entry)
            value_widget = entry
        props.connect(
            "notify::selected",
            lambda d, _p: self._set_rule(
                index,
                with_property(
                    split_rule(self._texts_at(index)), PROPERTIES[d.get_selected()]
                ),
            ),
        )
        qualifier.connect(
            "notify::selected",
            lambda d, _p: self._set_test(index, d.get_selected()),
        )
        remove = _remove_button(f"Remove rule {index + 1}", lambda: self._remove(index))
        for part in (props, qualifier, value_widget, remove):
            box.append(part)
        row.set_child(box)
        return row

    def _texts_at(self, index: int) -> str:
        rules = self._current()
        return rules[index] if index < len(rules) else ""

    def _set_test(self, index: int, position: int) -> None:
        parts = split_rule(self._texts_at(index))
        self._set_rule(
            index, RuleParts(parts.prop, TESTS[parts.prop][position], parts.value)
        )

    def _set_rule(self, index: int, parts: RuleParts) -> None:
        if self._updating:
            return
        rules = self._current()
        if index < len(rules) and rules[index] != join_rule(parts):
            rules[index] = join_rule(parts)
            self.commit(rules)

    def _edited_value(self, index: int, text: str) -> None:
        if self._updating:
            return
        parts = split_rule(self._texts_at(index))
        rules = self._current()
        new = join_rule(RuleParts(parts.prop, parts.test, text))
        if index < len(rules) and rules[index] != new:
            rules[index] = new
            # The entry already shows the text, so the row list is not rebuilt under the cursor.
            self._texts = list(rules)
            self.commit(rules, True)

    def _remove(self, index: int) -> None:
        rules = self._current()
        if index < len(rules):
            del rules[index]
            self.commit(rules)

    def _add_rule(self) -> None:
        self.commit([*self._current(), join_rule(split_rule(""))])


class AppSettingRow(SettingRow):
    """APP: the chosen app, and a popover with a search field and the host's app list, loaded in a worker thread (R5)."""

    def __init__(self, field: SettingField, ctx: RowContext) -> None:
        row = Adw.ActionRow(title=field.label)
        self.icon = Gtk.Image(icon_name="application-x-executable-symbolic")
        row.add_prefix(self.icon)
        self.popover = Gtk.Popover()
        self.search = Gtk.SearchEntry(placeholder_text="Search apps")
        self.status = Gtk.Label(
            label="Loading apps…",
            css_classes=["dim-label"],
            margin_top=6,
            margin_bottom=6,
        )
        self.list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"]
        )
        self.list.set_filter_func(self._matches)
        self.list.connect("row-activated", lambda _l, r: self._pick(r.app))
        scrolled = Gtk.ScrolledWindow(
            child=self.list, min_content_height=240, min_content_width=280
        )
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
            margin_top=6,
            margin_bottom=6,
            margin_start=6,
            margin_end=6,
        )
        for part in (self.search, self.status, scrolled):
            box.append(part)
        self.popover.set_child(box)
        self.choose = Gtk.MenuButton(
            label="Choose…", popover=self.popover, valign=Gtk.Align.CENTER
        )
        self.choose.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Choose {field.label}"]
        )
        row.add_suffix(self.choose)
        super().__init__(field, ctx, row)
        self.apps: list[InstalledApp] = []
        self._value = ""
        self.search.connect("search-changed", lambda _s: self.list.invalidate_filter())
        self.popover.connect("show", lambda _p: self.load_apps())

    def _matches(self, row: Gtk.ListBoxRow) -> bool:
        needle = self.search.get_text().strip().casefold()
        return not needle or needle in row.app.name.casefold()

    def _load(self, value: SettingValue) -> None:
        self._value = str(value)
        self._show_name()

    def _show_name(self) -> None:
        app = next((a for a in self.apps if a.id == self._value), None)
        self.row.set_title(self.field.label)
        shown = app.name if app else (self._value or "No app chosen")
        if hasattr(self.row, "set_subtitle"):
            self.row.set_subtitle(" · ".join(p for p in (shown, self.help_text) if p))
        if app and app.icon:
            self.icon.set_from_icon_name(app.icon)

    def load_apps(self) -> None:
        """Ask the host for the app list without blocking the window."""
        self.status.set_label("Loading apps…")
        self.status.set_visible(True)

        def work() -> None:
            try:
                apps, error = installed_apps(), None
            except (
                Exception
            ) as problem:  # the host lookup can fail in many ways; the popover says so
                apps, error = [], str(problem) or "The apps could not be listed."
            GLib.idle_add(self._loaded, apps, error)

        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, apps: list[InstalledApp], error: str | None) -> bool:
        self.apps = apps
        while (child := self.list.get_first_child()) is not None:
            self.list.remove(child)
        for app in apps:
            row = Adw.ActionRow(title=app.name, use_markup=False, activatable=True)
            row.add_prefix(
                Gtk.Image(icon_name=app.icon or "application-x-executable-symbolic")
            )
            row.app = app
            self.list.append(row)
        self.status.set_label(error or ("No apps found." if not apps else ""))
        self.status.set_visible(bool(error) or not apps)
        self._show_name()
        return False

    def _pick(self, app: InstalledApp) -> None:
        self.popover.popdown()
        self.commit(app.id)


def build_row(field: SettingField, ctx: RowContext) -> SettingRow:
    """The row for one setting field (`control_for` decides which)."""
    kind = control_for(field)
    row: SettingRow
    match kind:
        case (
            ControlKind.ENTRY
            | ControlKind.PASSWORD_ENTRY
            | ControlKind.COMMAND
            | ControlKind.FILE
            | ControlKind.FOLDER
        ):
            row = EntrySettingRow(field, ctx, kind)
        case ControlKind.MULTILINE | ControlKind.SCRIPT:
            row = TextViewSettingRow(field, ctx, kind)
        case ControlKind.NUMBER:
            row = NumberSettingRow(field, ctx)
        case ControlKind.SWITCH:
            row = SwitchSettingRow(field, ctx)
        case ControlKind.TOGGLE_GROUP:
            row = ToggleSettingRow(field, ctx)
        case ControlKind.COMBO:
            options = [(o.value, o.label) for o in field.options]
            row = DropdownSettingRow(field, ctx, lambda: options)
        case ControlKind.VARIABLE_COMBO:
            row = DropdownSettingRow(
                field,
                ctx,
                lambda: [(n, n) for n in ctx.variables()],
                "No variables yet",
            )
        case ControlKind.WORKFLOW_COMBO:
            row = DropdownSettingRow(
                field, ctx, ctx.workflows, "No other workflows yet"
            )
        case ControlKind.PATH_LIST:
            row = PathListSettingRow(field, ctx)
        case ControlKind.TEXT_LIST:
            row = TextListSettingRow(field, ctx)
        case ControlKind.FILE_RULES:
            row = FileRulesSettingRow(field, ctx)
        case ControlKind.APP_PICKER:
            row = AppSettingRow(field, ctx)
        case _:
            raise AssertionError(kind)
    row.kind = kind
    row.refresh()
    return row


__all__ = ["RowContext", "SettingRow", "build_row"]
