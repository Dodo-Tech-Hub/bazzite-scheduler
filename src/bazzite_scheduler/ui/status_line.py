"""The status line under the canvas: log toggle, spinner, status text, progress, and the warning count (FR-048)."""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from bazzite_scheduler.ui.model.run_session import StatusLine as StatusModel  # noqa: E402


class StatusBar(Gtk.Box):
    """Name `status-line`, role STATUS; the owner calls `update` after every session change."""

    def __init__(
        self,
        toggle_bottom_pane: Callable[[bool], None],
        show_first_warning: Callable[[], None],
        bottom_pane_shown: bool,
    ) -> None:
        super().__init__(
            spacing=8,
            margin_start=12,
            margin_end=12,
            margin_top=4,
            margin_bottom=4,
            accessible_role=Gtk.AccessibleRole.STATUS,
        )
        self.set_name("status-line")
        self.add_css_class("status-line")
        self.toggle = Gtk.ToggleButton(
            icon_name="view-list-symbolic", active=bottom_pane_shown
        )
        self.toggle.set_name("bottom-pane-toggle")
        self.toggle.set_tooltip_text("Show Log Pane")
        self.toggle.update_property([Gtk.AccessibleProperty.LABEL], ["Show Log Pane"])
        self.toggle.connect("toggled", lambda t: toggle_bottom_pane(t.get_active()))
        self.spinner = Adw.Spinner(visible=False)
        self.label = Gtk.Label(xalign=0, hexpand=True, ellipsize=3)
        self.label.set_name("status-text")
        self.progress = Gtk.LevelBar(
            min_value=0, max_value=1, valign=Gtk.Align.CENTER, visible=False
        )
        self.progress.set_size_request(120, -1)
        self.progress.set_name("status-progress")
        self.warnings = Gtk.Button(visible=False, css_classes=["flat"])
        self.warnings.set_name("warning-count")
        self.warnings.connect("clicked", lambda _b: show_first_warning())
        for part in (
            self.toggle,
            self.spinner,
            self.label,
            self.progress,
            self.warnings,
        ):
            self.append(part)

    def update(self, status: StatusModel, progress: float | None) -> None:
        """`progress` is the finished fraction while a run is active, else None."""
        self.label.set_label(status.text)
        self.update_property([Gtk.AccessibleProperty.LABEL], [status.text])
        self.spinner.set_visible(status.spinner)
        self.progress.set_visible(progress is not None)
        if progress is not None:
            self.progress.set_value(progress)
        count = status.warning_count
        self.warnings.set_visible(count > 0)
        noun = "warning" if count == 1 else "warnings"
        self.warnings.set_label(f"{count} {noun}")
        self.warnings.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"{count} {noun}. Show first warning"]
        )

    def set_bottom_pane_shown(self, shown: bool) -> None:
        self.toggle.set_active(shown)
