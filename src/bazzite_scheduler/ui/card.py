"""One card of the canvas: notch, header with status, settings body, and results and options footer (FR-029 to FR-034)."""

from collections.abc import Callable
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GObject, Gtk  # noqa: E402

from bazzite_scheduler.engine.contract import SettingField  # noqa: E402
from bazzite_scheduler.engine.model import Action  # noqa: E402
from bazzite_scheduler.engine.registry import Registry  # noqa: E402
from bazzite_scheduler.ui.model.canvas import (  # noqa: E402
    CardStatus,
    CardView,
    NotchState,
)
from bazzite_scheduler.ui.model.document import (  # noqa: E402
    Edit,
    RenameAction,
    SetSwitch,
)
from bazzite_scheduler.ui.model.settings_form import visible_fields  # noqa: E402
from bazzite_scheduler.ui.setting_rows import (  # noqa: E402
    RowContext,
    SettingRow,
    build_row,
)

STATUS_ICONS = {
    CardStatus.READY: None,
    CardStatus.WARNING: "dialog-warning-symbolic",
    CardStatus.NEXT: "go-next-symbolic",
    CardStatus.RUNNING: None,
    CardStatus.DONE: "object-select-symbolic",
    CardStatus.FAILED: "dialog-error-symbolic",
    CardStatus.SKIPPED: "media-skip-forward-symbolic",
}
NOTCH_ICONS = {
    NotchState.MATCH: "go-down-symbolic",
    NotchState.CONVERTED: "emblem-synchronizing-symbolic",
    NotchState.MISMATCH: "dialog-warning-symbolic",
    NotchState.IGNORED: "action-unavailable-symbolic",
    NotchState.NO_INPUT: "dialog-warning-symbolic",
}
NOTCH_CLASSES = {
    NotchState.IGNORED: "neutral",
    NotchState.CONVERTED: "converted",
    NotchState.MISMATCH: "warning",
    NotchState.NO_INPUT: "warning",
}


def card_menu(view: CardView) -> Gio.Menu:
    """The card menu (FR-035); its actions live in the `card` group of the canvas and act on the selected card."""
    menu = Gio.Menu()
    edit = Gio.Menu()
    edit.append("Rename", "card.rename")
    edit.append("Duplicate", "card.duplicate")
    edit.append("Enable" if view.disabled else "Disable", "card.toggle-disabled")
    edit.append("Ignore Input", "card.toggle-ignore-input")
    menu.append_section(None, edit)
    order = Gio.Menu()
    order.append("Move Up", "card.move-up")
    order.append("Move Down", "card.move-down")
    order.append("Show in Library", "card.show-in-library")
    menu.append_section(None, order)
    delete = Gio.Menu()
    delete.append("Remove", "card.remove")
    menu.append_section(None, delete)
    return menu


class CardItem(GObject.Object):
    """One entry of the `Gio.ListStore` behind the canvas: wraps the pure card view."""

    def __init__(self, view: CardView) -> None:
        super().__init__()
        self.view = view

    @property
    def action_id(self) -> str:
        return self.view.action_id


@dataclass(frozen=True)
class CardServices:
    """What a card needs from the open document."""

    registry: Registry
    get_action: Callable[[str], Action | None]
    row_context: Callable[[str, str], RowContext]  # action id, setting key
    edit: Callable[[Edit], bool]
    toggle_collapsed: Callable[[str], None]
    select: Callable[[str], None]
    remove: Callable[[str], None]


UNKNOWN_ERROR = (
    "This action is not available in this version. Its settings are shown read-only."
)


class CardRow(Gtk.ListBoxRow):
    """The widget of one card; `update` brings it to a new `CardView` without rebuilding unchanged parts."""

    def __init__(self, item: CardItem, services: CardServices) -> None:
        super().__init__(activatable=False)
        self.view = item.view
        self.services = services
        self.action_id = item.view.action_id
        self.set_name(f"card-{self.action_id}")
        self.add_css_class("card")
        self._updating = False
        self._setting_rows: dict[str, SettingRow] = {}
        self._shown_keys: tuple[str, ...] | None = None
        self._shown_results: object = None
        self._editable = True
        self._menu_disabled = item.view.disabled

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.notch = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, css_classes=["notch"])
        self.notch_icon = Gtk.Image()
        self.notch_label = Gtk.Label()
        self.notch.append(self.notch_icon)
        self.notch.append(self.notch_label)
        outer.append(self.notch)

        header = Gtk.Box(
            spacing=8, margin_top=8, margin_bottom=8, margin_start=8, margin_end=8
        )
        self.header = header
        self.collapse = Gtk.ToggleButton(
            icon_name="pan-down-symbolic", css_classes=["flat"], valign=Gtk.Align.CENTER
        )
        self.collapse.connect("toggled", self._collapse_toggled)
        self.icon = Gtk.Image()
        titles = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER
        )
        self.title = Gtk.EditableLabel(halign=Gtk.Align.START, css_classes=["heading"])
        self.title.set_name("card-title")
        self.title.connect("notify::editing", self._title_editing)
        self.subtitle = Gtk.Label(
            xalign=0, ellipsize=3, css_classes=["dim-label", "caption"]
        )
        titles.append(self.title)
        titles.append(self.subtitle)
        self.status_icon = Gtk.Image()
        self.spinner = Adw.Spinner()
        self.status_label = Gtk.Label(css_classes=["caption"])
        status = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        status.set_name("card-status")
        for part in (self.spinner, self.status_icon, self.status_label):
            status.append(part)
        self.status = status
        self.menu_button = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            css_classes=["flat"],
            valign=Gtk.Align.CENTER,
            menu_model=card_menu(item.view),
        )
        self.menu_button.set_name("card-menu")
        self.menu_button.connect("notify::active", self._menu_toggled)
        self.remove_button = Gtk.Button(
            icon_name="edit-delete-symbolic",
            css_classes=["flat"],
            valign=Gtk.Align.CENTER,
        )
        self.remove_button.set_name("card-remove")
        self.remove_button.connect(
            "clicked", lambda _b: self.services.remove(self.action_id)
        )
        for part in (
            self.collapse,
            self.icon,
            titles,
            status,
            self.menu_button,
            self.remove_button,
        ):
            header.append(part)
        outer.append(header)

        self.error_label = Gtk.Label(
            xalign=0,
            wrap=True,
            visible=False,
            css_classes=["error"],
            margin_start=12,
            margin_end=12,
            margin_bottom=6,
        )
        # ponytail: a plain box instead of Adw.PreferencesGroup, because each setting row sits in its own boxed list (help and problem text go below it); switch to a group if the rows' help moves into subtitles only.
        self.group = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            margin_start=12,
            margin_end=12,
            margin_bottom=8,
        )
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.append(self.error_label)
        body.append(self.group)
        self.body = Gtk.Revealer(child=body, reveal_child=True)
        outer.append(self.body)

        self.footer = Gtk.Revealer(child=self._build_footer(), reveal_child=True)
        outer.append(self.footer)
        self.set_child(outer)
        self.update(item.view, True)

    def _build_footer(self) -> Gtk.Widget:
        # Not homogeneous: the empty Results page would otherwise be as tall as the Options page.
        stack = Adw.ViewStack(vhomogeneous=False)
        self.results_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=2,
            margin_start=12,
            margin_end=12,
            margin_bottom=4,
        )
        stack.add_titled(self.results_box, "results", "Results")
        options = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE,
            css_classes=["boxed-list"],
            margin_start=12,
            margin_end=12,
            margin_bottom=8,
        )
        self.show_when_run = Adw.SwitchRow(
            title="Show this action when the workflow runs"
        )
        self.ignore_input = Adw.SwitchRow(title="Ignore this action's input")
        self.show_when_run.connect(
            "notify::active", lambda r, _p: self._switch("show_when_run", r)
        )
        self.ignore_input.connect(
            "notify::active", lambda r, _p: self._switch("ignore_input", r)
        )
        options.append(self.show_when_run)
        options.append(self.ignore_input)
        stack.add_titled(options, "options", "Options")
        switcher = Adw.InlineViewSwitcher(
            stack=stack,
            margin_start=12,
            margin_end=12,
            margin_top=2,
            margin_bottom=2,
            halign=Gtk.Align.START,
        )
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(switcher)
        box.append(stack)
        return box

    def _switch(self, name: str, row: Adw.SwitchRow) -> None:
        if not self._updating:
            self.services.edit(SetSwitch(self.action_id, name, row.get_active()))  # type: ignore[arg-type]

    def _title_editing(
        self, label: Gtk.EditableLabel, _pspec: GObject.ParamSpec
    ) -> None:
        """Committing the title renames the card; the action name returns when it is emptied (US4.3)."""
        if self._updating or label.get_editing():
            return
        text = label.get_text()
        if text != self.view.title:
            self.services.edit(RenameAction(self.action_id, text))
        # Show whatever the document holds now (an unchanged or refused rename restores the old title).
        label.set_text(self.view.title)

    def _menu_toggled(self, button: Gtk.MenuButton, _pspec: GObject.ParamSpec) -> None:
        """The menu acts on the selected card, so opening it selects this one."""
        if button.get_active() and not self._updating:
            self.services.select(self.action_id)

    def start_rename(self) -> None:
        self.title.start_editing()

    def _collapse_toggled(self, button: Gtk.ToggleButton) -> None:
        if not self._updating:
            self.services.toggle_collapsed(self.action_id)

    def set_editable(self, editable: bool) -> None:
        self._editable = editable
        self.group.set_sensitive(editable)
        self.show_when_run.set_sensitive(editable)
        self.ignore_input.set_sensitive(editable)
        self.remove_button.set_sensitive(editable)
        self.title.set_sensitive(editable)

    def update(self, view: CardView, editable: bool = True) -> None:
        self.view = view
        self._updating = True
        try:
            self._update_header(view)
            self._update_body(view)
            self._update_footer(view)
            self.set_editable(editable)
        finally:
            self._updating = False

    def _update_header(self, view: CardView) -> None:
        self.update_property(
            [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
            [view.accessible_label, view.accessible_description],
        )
        if not self.title.get_editing() and self.title.get_text() != view.title:
            self.title.set_text(view.title)
        self.menu_button.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Menu for {view.title}"]
        )
        self.remove_button.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Remove {view.title}"]
        )
        self.remove_button.set_tooltip_text(f"Remove {view.title}")
        if view.disabled != self._menu_disabled:
            self._menu_disabled = view.disabled
            self.menu_button.set_menu_model(card_menu(view))
        self.subtitle.set_label(view.subtitle or "")
        self.subtitle.set_visible(bool(view.subtitle))
        self.icon.set_from_icon_name(view.icon_name)
        (self.add_css_class if view.disabled else self.remove_css_class)(
            "disabled-card"
        )
        self.collapse.set_active(not view.collapsed)
        self.collapse.set_icon_name(
            "pan-end-symbolic" if view.collapsed else "pan-down-symbolic"
        )
        verb = "Expand" if view.collapsed else "Collapse"
        self.collapse.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"{verb} {view.title}"]
        )
        notch = view.notch
        self.notch.set_visible(notch.state is not NotchState.NONE)
        for css in set(NOTCH_CLASSES.values()):
            self.notch.remove_css_class(css)
        if notch.state in NOTCH_CLASSES:
            self.notch.add_css_class(NOTCH_CLASSES[notch.state])
        if notch.state in NOTCH_ICONS:
            self.notch_icon.set_from_icon_name(NOTCH_ICONS[notch.state])
        self.notch_label.set_label(notch.text)
        icon = STATUS_ICONS[view.status]
        self.status_icon.set_visible(icon is not None)
        if icon:
            self.status_icon.set_from_icon_name(icon)
        self.spinner.set_visible(view.status is CardStatus.RUNNING)
        self.status_label.set_label(
            "" if view.status is CardStatus.READY else view.status_text
        )
        self.status_icon.update_property(
            [Gtk.AccessibleProperty.LABEL], [view.status_text]
        )
        self.body.set_reveal_child(not view.collapsed)
        self.footer.set_reveal_child(not view.collapsed)

    def _update_body(self, view: CardView) -> None:
        action = self.services.get_action(view.action_id)
        definition = self.services.registry.get(action.definition) if action else None
        error = view.error or (UNKNOWN_ERROR if view.unknown else "")
        self.error_label.set_label(error)
        self.error_label.set_visible(bool(error))
        if action is None:
            return
        if definition is None:
            self._show_unknown(action)
            return
        fields = visible_fields(definition, action)
        keys = tuple(f.key for f in fields)
        if keys != self._shown_keys:
            self._rebuild_rows(fields)
        for key, row in self._setting_rows.items():
            row.refresh()
            row.set_problem(view.setting_problems.get(key))

    def _clear_group(self) -> None:
        while (child := self.group.get_first_child()) is not None:
            self.group.remove(child)
        self._setting_rows = {}

    def _rebuild_rows(self, fields: tuple[SettingField, ...]) -> None:
        self._clear_group()
        for field in fields:
            row = build_row(field, self.services.row_context(self.action_id, field.key))
            self._setting_rows[field.key] = row
            self.group.append(row.widget)
        self._shown_keys = tuple(f.key for f in fields)

    def _show_unknown(self, action: Action) -> None:
        if self._shown_keys == ("<unknown>",):
            return
        self._clear_group()
        for key, value in action.settings.items():
            row = Adw.ActionRow(title=key, subtitle=str(value), use_markup=False)
            shown = Gtk.ListBox(
                selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"]
            )
            shown.append(row)
            self.group.append(shown)
        self._shown_keys = ("<unknown>",)

    def _update_footer(self, view: CardView) -> None:
        self.show_when_run.set_visible(view.can_show_when_run)
        self.ignore_input.set_visible(view.accepts_input)
        if self.show_when_run.get_active() != view.show_when_run:
            self.show_when_run.set_active(view.show_when_run)
        if self.ignore_input.get_active() != view.ignore_input:
            self.ignore_input.set_active(view.ignore_input)
        if view.results == self._shown_results and self._shown_results is not None:
            return
        self._shown_results = view.results
        while (child := self.results_box.get_first_child()) is not None:
            self.results_box.remove(child)
        results = view.results
        if results is None:
            self.results_box.append(
                Gtk.Label(label="No results yet", xalign=0, css_classes=["dim-label"])
            )
            self._shown_results = None
            return
        self.results_box.append(
            Gtk.Label(
                label=f"{results.kind.value.title()}: {results.count}",
                xalign=0,
                css_classes=["heading"],
            )
        )
        for value in results.first_values:
            self.results_box.append(
                Gtk.Label(label=value, xalign=0, ellipsize=3, selectable=True)
            )
        if results.more:
            self.results_box.append(
                Gtk.Label(
                    label=f"and {results.more} more",
                    xalign=0,
                    css_classes=["dim-label"],
                )
            )


__all__ = ["CardItem", "CardRow", "CardServices"]
