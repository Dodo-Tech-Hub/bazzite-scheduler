"""The canvas: the cards as a `Gtk.ListBox` bound to a `Gio.ListStore`, drag and drop, and scrolling (FR-025, FR-037, FR-051, research R4 and R6)."""

from collections.abc import Callable, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Graphene, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import Action, SettingValue  # noqa: E402
from bazzite_scheduler.ui.card import CardItem, CardRow, CardServices  # noqa: E402
from bazzite_scheduler.ui.model.canvas import CanvasModel, CardStatus, insert_index  # noqa: E402
from bazzite_scheduler.ui.model.document import SetSetting, WorkflowDocument  # noqa: E402
from bazzite_scheduler.ui.model.run_session import ACTIVE, UiRunState  # noqa: E402
from bazzite_scheduler.ui.setting_rows import RowContext  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext, support_for  # noqa: E402

HINT = "Drag actions here, or double-click an action in the library."
EDGE = 48  # px from the top or bottom where dragging scrolls
SCROLL_STEP = 12.0
SCROLL_INTERVAL_MS = 30
MARKERS = ("drop-before", "drop-after")


class LibraryActionDrag(GObject.Object):
    """What a library row offers while dragged: the action definition id (research R6)."""

    def __init__(self, definition_id: str) -> None:
        super().__init__()
        self.definition_id = definition_id


class CardDrag(GObject.Object):
    """What a card header offers while dragged: the action id."""

    def __init__(self, action_id: str) -> None:
        super().__init__()
        self.action_id = action_id


def drag_content(item: GObject.Object) -> Gdk.ContentProvider:
    """A content provider carrying one of the two drag objects, so text fields never accept it as text."""
    value = GObject.Value()
    value.init(type(item).__gtype__)
    value.set_object(item)
    return Gdk.ContentProvider.new_for_value(value)


class Canvas(Gtk.ScrolledWindow):
    def __init__(
        self,
        model: CanvasModel,
        document: WorkflowDocument,
        context: EditorContext,
        workflow_choices: Callable[[], Sequence[tuple[str, str]]],
        add_at: Callable[[str, int], bool],
    ) -> None:
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.set_name("canvas")
        self.model = model
        self.document = document
        self._add_at = add_at
        self._workflow_choices = workflow_choices
        self.rows: dict[str, CardRow] = {}
        self._updating = False
        self._timer = 0
        self._scroll_delta = 0.0
        self._follow = True
        self._ours = False
        self._failed_seen: str | None = None
        self._previous_state = UiRunState.IDLE
        self.services = CardServices(
            registry=model.registry,
            get_action=self._action,
            row_context=self._row_context,
            edit=context.edit,
            toggle_collapsed=model.toggle_collapsed,
        )
        self.edit = context.edit

        self.content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_top=12,
            margin_bottom=12,
            margin_start=12,
            margin_end=12,
        )
        self.header_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.header_slot.set_name("type-header")
        support = support_for(document.workflow.type)
        if support and support.header:
            self.header_slot.append(support.header(context))
        self.content.append(self.header_slot)
        self.empty = Adw.StatusPage(title=HINT, icon_name="list-add-symbolic")
        self.empty.set_name("canvas-empty")
        self.content.append(self.empty)
        self.store = Gio.ListStore.new(CardItem)
        self.cards = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["cards"]
        )
        self.cards.set_name("cards")
        self.cards.update_property([Gtk.AccessibleProperty.LABEL], ["Cards"])
        self.cards.bind_model(self.store, self._create_row)
        self.cards.connect("row-selected", self._row_selected)
        self.content.append(self.cards)
        self.set_child(Adw.Clamp(child=self.content, maximum_size=900))

        target = Gtk.DropTarget(actions=Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        target.set_gtypes([LibraryActionDrag.__gtype__, CardDrag.__gtype__])
        target.connect("motion", lambda _t, x, y: self.drag_motion(y))
        target.connect("leave", lambda _t: self.drag_leave())
        target.connect("drop", lambda _t, value, _x, y: self.drop(value, y))
        self.content.add_controller(target)
        self.get_vadjustment().connect("value-changed", self._scrolled)

        model.subscribe(self.refresh)
        self.refresh()

    # Document access for the rows

    def _action(self, action_id: str) -> Action | None:
        return next(
            (a for a in self.document.workflow.actions if a.id == action_id), None
        )

    def _row_context(self, action_id: str, key: str) -> RowContext:
        document = self.document

        def get() -> SettingValue:
            action = self._action(action_id)
            if action is None:
                return ""
            if key in action.settings:
                return action.settings[key]
            definition = self.model.registry.get(action.definition)
            field = (
                next((f for f in definition.settings if f.key == key), None)
                if definition
                else None
            )
            return field.default if field else ""

        def set_(value: SettingValue, text_like: bool) -> None:
            self.edit(SetSetting(action_id, key, value, text_like))

        return RowContext(
            get=get,
            set=set_,
            end_merge=document.end_merge,
            variables=lambda: [v.name for v in document.workflow.variables],
            workflows=lambda: [
                (i, n) for i, n in self._workflow_choices() if i != document.workflow.id
            ],
        )

    # Cards

    def _create_row(self, item: CardItem) -> Gtk.Widget:
        row = CardRow(item, self.services)
        self.rows[item.action_id] = row
        return row

    def refresh(self) -> None:
        """Bring the list store and every card to the model; the store is spliced only where the cards differ (R4)."""
        views = self.model.cards
        old = [item.action_id for item in self.store]
        new = [view.action_id for view in views]
        prefix = 0
        while prefix < min(len(old), len(new)) and old[prefix] == new[prefix]:
            prefix += 1
        suffix = 0
        while (
            suffix < min(len(old), len(new)) - prefix
            and old[len(old) - 1 - suffix] == new[len(new) - 1 - suffix]
        ):
            suffix += 1
        removed = len(old) - prefix - suffix
        added = [CardItem(v) for v in views[prefix : len(new) - suffix]]
        self._updating = True
        try:
            if removed or added:
                self.store.splice(prefix, removed, added)
            for key in set(self.rows) - set(new):
                del self.rows[key]
            editable = not self.document.read_only
            for view in views:
                self.rows[view.action_id].update(view, editable)
            self._sync_selection()
        finally:
            self._updating = False
        self.empty.set_visible(not views)
        self.cards.set_visible(bool(views))
        self._follow_run(views)

    def _sync_selection(self) -> None:
        selected = self.model.selected
        row = self.rows.get(selected) if selected else None
        current = self.cards.get_selected_row()
        if row is None:
            if current is not None:
                self.cards.unselect_all()
        elif current is not row:
            self.cards.select_row(row)

    def _row_selected(self, _box: Gtk.ListBox, row: CardRow | None) -> None:
        if self._updating:
            return
        self.model.select(row.action_id if row else None)

    # Drag and drop (R6)

    def row_bounds(self) -> list[tuple[float, float]]:
        """(top, height) of each card row in the coordinates of the content box."""
        bounds: list[tuple[float, float]] = []
        for item in self.store:
            row = self.rows.get(item.action_id)
            found = row.compute_bounds(self.content) if row else None
            if found is not None and found[0]:
                rect = found[1]
                bounds.append((rect.get_y(), rect.get_height()))
        return bounds

    def drop_index(self, y: float) -> int:
        return insert_index(y, self.row_bounds())

    def _show_marker(self, index: int) -> None:
        self.clear_markers()
        rows = [self.rows[i.action_id] for i in self.store if i.action_id in self.rows]
        if not rows:
            return
        if index < len(rows):
            rows[index].add_css_class("drop-before")
        else:
            rows[-1].add_css_class("drop-after")

    def clear_markers(self) -> None:
        for row in self.rows.values():
            for marker in MARKERS:
                row.remove_css_class(marker)

    def drag_motion(self, y: float) -> Gdk.DragAction:
        self._show_marker(self.drop_index(y))
        self._edge_scroll(y)
        return Gdk.DragAction.COPY

    def drag_leave(self) -> None:
        self.clear_markers()
        self._stop_scroll()

    def drop(self, value: object, y: float) -> bool:
        index = self.drop_index(y)
        self.drag_leave()
        if isinstance(value, LibraryActionDrag):
            return self._add_at(value.definition_id, index)
        # ponytail: moving cards by dragging a header arrives with the card editing tasks (CardDrag is accepted but ignored until then).
        return False

    def _edge_scroll(self, content_y: float) -> None:
        found = self.content.compute_point(self, Graphene.Point().init(0.0, content_y))
        if not found[0]:
            return
        y = found[1].y
        height = self.get_height()
        if y < EDGE:
            self._scroll_delta = -SCROLL_STEP
        elif y > height - EDGE:
            self._scroll_delta = SCROLL_STEP
        else:
            self._stop_scroll()
            return
        if not self._timer:
            self._timer = GLib.timeout_add(SCROLL_INTERVAL_MS, self._scroll_tick)

    def _scroll_tick(self) -> bool:
        adjustment = self.get_vadjustment()
        self._set_scroll(adjustment.get_value() + self._scroll_delta)
        return True

    def _stop_scroll(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._scroll_delta = 0.0

    @property
    def edge_scrolling(self) -> bool:
        return bool(self._timer)

    # Scrolling to cards (FR-051)

    def _set_scroll(self, value: float) -> None:
        adjustment = self.get_vadjustment()
        top = max(0.0, min(value, adjustment.get_upper() - adjustment.get_page_size()))
        self._ours = True
        try:
            adjustment.set_value(top)
        finally:
            self._ours = False

    def _scrolled(self, _adjustment: Gtk.Adjustment) -> None:
        if not self._ours and self._timer == 0:
            self._follow = False

    def reveal(self, action_id: str) -> None:
        """Scroll so the card is fully in view when it fits."""
        row = self.rows.get(action_id)
        found = row.compute_bounds(self.content) if row else None
        if found is None or not found[0]:
            return
        adjustment = self.get_vadjustment()
        top = found[1].get_y() + self.content.get_margin_top()
        bottom = top + found[1].get_height()
        value = adjustment.get_value()
        page = adjustment.get_page_size()
        if top < value:
            self._set_scroll(top - 6)
        elif bottom > value + page:
            self._set_scroll(bottom - page + 6)

    def _follow_run(self, views: Sequence[object]) -> None:
        session = self.model.session
        state = session.state
        if state in (UiRunState.STARTING,) or (
            state in ACTIVE and self._previous_state is UiRunState.IDLE
        ):
            self._follow = True
        self._previous_state = state
        cards = self.model.cards
        failed = next((c for c in cards if c.status is CardStatus.FAILED), None)
        if failed is None:
            self._failed_seen = None
        elif failed.action_id != self._failed_seen:
            self._failed_seen = failed.action_id
            GLib.idle_add(self._reveal_later, failed.action_id)
            return
        if (
            self._follow
            and state in ACTIVE
            and state is not UiRunState.PAUSED
            and session.current is not None
            and 0 <= session.current < len(cards)
        ):
            GLib.idle_add(self._reveal_later, cards[session.current].action_id)

    def _reveal_later(self, action_id: str) -> bool:
        self.reveal(action_id)
        return False


__all__ = ["Canvas", "CardDrag", "LibraryActionDrag", "drag_content"]
