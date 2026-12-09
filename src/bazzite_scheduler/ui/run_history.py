"""The History page of the bottom pane (004 FR-026, FR-027)."""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from bazzite_scheduler.engine.model import RunRecord  # noqa: E402
from bazzite_scheduler.ui.model.run_history import HistoryRow, history_rows  # noqa: E402


class RunHistory(Gtk.Box):  # type: ignore[misc]
    def __init__(
        self,
        list_records: Callable[[], list[RunRecord]],
        show_log: Callable[[str], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_name("run-history")
        self._list_records = list_records
        self._show_log = show_log
        self._rows: tuple[HistoryRow, ...] | None = None

        self.list_box = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE,
            activate_on_single_click=True,
            margin_top=6,
            margin_bottom=6,
            margin_start=6,
            margin_end=6,
            css_classes=["boxed-list"],
        )
        self.list_box.set_name("run-history-list")
        self.list_box.update_property([Gtk.AccessibleProperty.LABEL], ["Run History"])
        self.list_box.set_placeholder(
            Gtk.Label(label="No runs yet", css_classes=["dim-label"])
        )
        self.list_box.connect("row-activated", self._activated)
        self.append(Gtk.ScrolledWindow(child=self.list_box, vexpand=True))
        self.refresh()

    def refresh(self) -> None:
        rows = history_rows(self._list_records())
        if rows == self._rows:
            return
        self._rows = rows
        self.list_box.remove_all()
        for item in rows:
            details = f"{item.trigger} · {item.duration} · {item.result}"
            content = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                margin_top=6,
                margin_bottom=6,
                margin_start=12,
                margin_end=12,
            )
            content.append(Gtk.Label(label=item.start, xalign=0))
            content.append(
                Gtk.Label(label=details, xalign=0, wrap=True, css_classes=["dim-label"])
            )
            row = Gtk.ListBoxRow(child=content, selectable=False)
            row.update_property(
                [Gtk.AccessibleProperty.LABEL], [f"{item.start}, {details}"]
            )
            self.list_box.append(row)

    def _activated(self, _list_box: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        index = row.get_index()
        if self._rows is not None and 0 <= index < len(self._rows):
            self._show_log(self._rows[index].run_id)
