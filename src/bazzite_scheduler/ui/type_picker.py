"""The type picker: one tile per workflow type, used for New and, later, Change Type (FR-011 to FR-013)."""

from collections.abc import Callable, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import WorkflowType  # noqa: E402
from bazzite_scheduler.ui.types import TYPES, TypeSupport  # noqa: E402


class TypePicker(Adw.Dialog):
    def __init__(
        self,
        on_create: Callable[[WorkflowType], None],
        types: Sequence[TypeSupport] | None = None,
        title: str = "New Workflow",
        create_label: str = "Create",
        current: WorkflowType | None = None,
    ) -> None:
        super().__init__(title=title, content_width=520)
        self.set_name("type-picker")
        self._on_create = on_create
        self.types = list(types if types is not None else TYPES)
        # Change Type opens with the workflow's own type selected.
        self.selected = next(
            (t for t in self.types if t.type == current), self.types[0]
        )
        self.tiles: dict[WorkflowType, Gtk.ToggleButton] = {}
        self._last_click: tuple[Gtk.ToggleButton, int] | None = None

        tiles = Gtk.FlowBox(
            row_spacing=12,
            column_spacing=12,
            min_children_per_line=2,
            max_children_per_line=3,
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True,
        )
        first: Gtk.ToggleButton | None = None
        for support in self.types:
            tile = Gtk.ToggleButton(css_classes=["card"])
            tile.set_name(f"type-tile-{support.type.value}")
            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=6,
                margin_top=12,
                margin_bottom=12,
                margin_start=12,
                margin_end=12,
            )
            box.append(Gtk.Image(icon_name=support.icon_name, pixel_size=48))
            box.append(Gtk.Label(label=support.title, css_classes=["title-3"]))
            box.append(
                Gtk.Label(
                    label=support.tile_summary,
                    wrap=True,
                    justify=Gtk.Justification.CENTER,
                    css_classes=["dim-label"],
                    max_width_chars=24,
                )
            )
            tile.set_child(box)
            tile.update_property(
                [Gtk.AccessibleProperty.LABEL],
                [f"{support.title}: {support.tile_summary}"],
            )
            if first is None:
                first = tile
            else:
                tile.set_group(first)
            tile.connect("toggled", self._toggled, support)
            tile.connect("activate", lambda _t: self.create())
            tile.connect("clicked", self._clicked)
            self.tiles[support.type] = tile
            tiles.append(tile)
            # The wrapper would be a second Tab stop that does nothing.
            tile.get_parent().set_focusable(False)
        assert first is not None  # noqa: S101

        self.description = Gtk.Label(wrap=True, xalign=0, margin_top=12)
        self.description.set_name("type-description")
        self.description.set_label(self.selected.tile_description)
        self.tiles[self.selected.type].set_active(True)

        header = Adw.HeaderBar(
            show_end_title_buttons=False, show_start_title_buttons=False
        )
        cancel = Gtk.Button(label="Cancel")
        cancel.set_name("type-cancel")
        cancel.connect("clicked", lambda _b: self.close())
        self.create_button = Gtk.Button(
            label=create_label, css_classes=["suggested-action"]
        )
        self.create_button.set_name("type-create")
        self.create_button.connect("clicked", lambda _b: self.create())
        header.pack_start(cancel)
        header.pack_end(self.create_button)

        body = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=12,
            margin_bottom=18,
            margin_start=18,
            margin_end=18,
        )
        body.append(tiles)
        body.append(self.description)
        view = Adw.ToolbarView()
        view.add_top_bar(header)
        # Only the tiles scroll on a short screen, so Cancel and Create stay reachable.
        view.set_content(
            Gtk.ScrolledWindow(
                child=body,
                hscrollbar_policy=Gtk.PolicyType.NEVER,
                propagate_natural_height=True,
            )
        )
        self.set_child(view)
        self.set_default_widget(self.create_button)
        self.set_focus(first)

    def _clicked(self, tile: Gtk.ToggleButton) -> None:
        """Create on a double-click. A click gesture on the tile never sees the second press, because the button claims it."""
        now = GLib.get_monotonic_time() // 1000
        previous, self._last_click = self._last_click, (tile, now)
        limit = tile.get_settings().get_property("gtk-double-click-time")
        if previous is not None and previous[0] is tile and now - previous[1] <= limit:
            self.create()

    def _toggled(self, tile: Gtk.ToggleButton, support: TypeSupport) -> None:
        if tile.get_active():
            self.selected = support
            self.description.set_label(support.tile_description)

    def create(self) -> None:
        """Close the dialog and hand the selected type on."""
        chosen = self.selected.type
        self.close()
        self._on_create(chosen)


__all__ = ["TypePicker"]
