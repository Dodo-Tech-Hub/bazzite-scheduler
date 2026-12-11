"""The Log page of the bottom pane: run selector, Copy Log, and the log tree (FR-044 to FR-046)."""

from collections.abc import Callable
from typing import Any, ClassVar

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GObject, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import LogLevel, RunRecord, Trigger  # noqa: E402
from bazzite_scheduler.ui.model.run_history import run_trigger_label  # noqa: E402
from bazzite_scheduler.ui.model.run_session import (  # noqa: E402
    LEVEL_LABELS,
    LogRow,
    RunSession,
    UiRunState,
    format_duration,
    log_text,
    rows_from_record,
)

CURRENT = "current"


class LogItem(GObject.Object):
    """One log row; its children are the rows nested under it."""

    __gsignals__: ClassVar[dict[str, Any]] = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ())
    }

    def __init__(self, row: LogRow) -> None:
        super().__init__()
        self.row = row
        self.children = Gio.ListStore.new(LogItem)

    def set_row(self, row: LogRow) -> None:
        if row != self.row:
            self.row = row
            self.emit("changed")


def run_label(record: RunRecord) -> str:
    result = record.result.value.capitalize() if record.result else "Running"
    trigger = run_trigger_label(record)
    if record.trigger is not Trigger.EVENT:
        trigger = trigger.replace("_", " ").capitalize()
    return f"{record.started:%Y-%m-%d %H:%M:%S}, {trigger}, {result}"


class LogPane(Gtk.Box):
    """Shows the live run of the session, or a stored record picked in the selector."""

    def __init__(
        self,
        session: RunSession,
        list_records: Callable[[], list[RunRecord]],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.set_name("log-pane")
        self.session = session
        self._list_records = list_records
        self._records: list[RunRecord] = []
        self._entries: list[
            str
        ] = []  # run ids of the selector, `CURRENT` for an unstored live run
        self._shown_id: str | None = None
        self._shown: list[LogRow] = []
        self._items: list[LogItem] = []
        self._stack: list[LogItem] = []
        self._updating = False

        self.selector = Gtk.DropDown(model=Gtk.StringList.new([]), hexpand=True)
        self.selector.set_name("run-selector")
        self.selector.update_property([Gtk.AccessibleProperty.LABEL], ["Shown Run"])
        self.selector.connect("notify::selected", self._selected)
        copy = Gtk.Button(label="Copy Log", action_name="win.copy-log")
        top = Gtk.Box(spacing=6, margin_start=6, margin_end=6, margin_top=6)
        top.append(self.selector)
        top.append(copy)
        self.append(top)

        self.roots = Gio.ListStore.new(LogItem)
        self.tree = Gtk.TreeListModel.new(
            self.roots, False, True, lambda item: item.children
        )
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup)
        factory.connect("bind", self._bind)
        factory.connect("unbind", self._unbind)
        self.view = Gtk.ListView(
            model=Gtk.NoSelection(model=self.tree), factory=factory, vexpand=True
        )
        self.view.set_name("log")
        self.view.update_property([Gtk.AccessibleProperty.LABEL], ["Run Log"])
        scroller = Gtk.ScrolledWindow(child=self.view, vexpand=True)
        self.scroller = scroller
        self.append(scroller)
        self.refresh()

    # Rows

    def _setup(
        self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem
    ) -> None:
        box = Gtk.Box(spacing=8)
        icon = Gtk.Image()
        message = Gtk.Label(xalign=0, hexpand=True, wrap=True, selectable=True)
        duration = Gtk.Label(css_classes=["dim-label", "caption"])
        time = Gtk.Label(css_classes=["dim-label", "caption"])
        for part in (icon, message, duration, time):
            box.append(part)
        expander = Gtk.TreeExpander(child=box)
        list_item.set_child(expander)

    def _bind(
        self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem
    ) -> None:
        row = list_item.get_item()
        expander = list_item.get_child()
        expander.set_list_row(row)
        item = row.get_item()

        def fill(*_args: object) -> None:
            box = expander.get_child()
            icon = box.get_first_child()
            message = icon.get_next_sibling()
            duration = message.get_next_sibling()
            time = duration.get_next_sibling()
            data = item.row
            icon.set_from_icon_name(data.icon_name)
            icon.set_visible(data.level is not LogLevel.INFO)
            # Errors and warnings carry a text label as well as the icon (FR-044).
            message.set_label(f"{LEVEL_LABELS[data.level]}{data.message}")
            duration.set_label(
                format_duration(data.duration_ms)
                if data.duration_ms is not None
                else ""
            )
            time.set_label(data.time)

        fill()
        item._handler = item.connect("changed", fill)

    def _unbind(
        self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem
    ) -> None:
        item = list_item.get_item().get_item()
        handler = getattr(item, "_handler", None)
        if handler is not None:
            item.disconnect(handler)
            item._handler = None

    # Shown rows

    def _clear(self) -> None:
        self.roots.remove_all()
        self._items, self._stack = [], []

    def _append(self, row: LogRow) -> None:
        item = LogItem(row)
        self._items.append(item)
        # A row is a child of the nearest earlier row one level up (FR-044).
        del self._stack[row.depth :]
        parent = self._stack[-1] if self._stack else None
        (parent.children if parent is not None else self.roots).append(item)
        self._stack.append(item)

    def _show(self, run_id: str | None, rows: list[LogRow]) -> None:
        if run_id != self._shown_id or len(rows) < len(self._items):
            self._clear()
            self._shown_id = run_id
        for item, row in zip(self._items, rows, strict=False):
            item.set_row(row)  # a duration arrived
        for row in rows[len(self._items) :]:
            self._append(row)
        self._shown = rows

    def shown_rows(self) -> list[LogRow]:
        return self._shown

    def shown_text(self) -> str:
        """The log of the shown run as plain text (Copy Log, FR-046)."""
        return log_text(self._shown)

    def copy(self) -> None:
        display = Gdk.Display.get_default()
        if display is not None and self._shown:
            display.get_clipboard().set(self.shown_text())

    # Selector (FR-045)

    def refresh(self) -> None:
        """Bring the selector and the rows up to date with the session; called after every session change."""
        session = self.session
        previous = self._current_entry()
        if session.run_id != getattr(self, "_session_run", None):
            self._session_run = session.run_id
            previous = None  # a new run is shown at once
        # The stored records change only when a run starts or ends.
        key = (session.run_id, session.state)
        if key != getattr(self, "_records_key", None) or not self._entries:
            if session.state is UiRunState.RUNNING and session.run_id is None:
                previous = None  # a run of another process began: show it at once
            self._records_key = key
            self._records = self._list_records()
            self._rebuild_selector(previous)
        self._update_rows()

    def show_run(self, run_id: str) -> bool:
        """Pick the stored run `run_id` in the selector (the Show Run notification button); False when it is not listed."""
        self._records = self._list_records()
        self._rebuild_selector(run_id)
        self._update_rows()
        return run_id in self._entries

    def _current_entry(self) -> str | None:
        position = self.selector.get_selected()
        return self._entries[position] if position < len(self._entries) else None

    def _rebuild_selector(self, keep: str | None) -> None:
        session = self.session
        entries: list[str] = []
        labels: list[str] = []
        stored = {r.run_id for r in self._records}
        if session.run_id is not None and session.run_id not in stored:
            entries.append(session.run_id)
            labels.append("Current run")
        for record in self._records:
            entries.append(record.run_id)
            labels.append(run_label(record))
        self._updating = True
        try:
            self._entries = entries
            self.selector.set_model(Gtk.StringList.new(labels or ["No runs yet"]))
            position = entries.index(keep) if keep in entries else 0
            self.selector.set_selected(position)
        finally:
            self._updating = False

    def _selected(self, *_args: object) -> None:
        if not self._updating:
            self._update_rows()

    def _update_rows(self) -> None:
        entry = self._current_entry()
        if entry is None:
            self._show(None, [])
        elif entry == self.session.run_id:
            self._show(entry, list(self.session.log))
        else:
            record = next((r for r in self._records if r.run_id == entry), None)
            self._show(entry, rows_from_record(record) if record else [])
