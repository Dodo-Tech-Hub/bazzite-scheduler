"""The canvas: the cards as a `Gtk.ListBox` bound to a `Gio.ListStore`, drag and drop, and scrolling (FR-025, FR-037, FR-051, research R4 and R6)."""

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Graphene, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import Action, SettingValue, WorkflowType  # noqa: E402
from bazzite_scheduler.ui.card import CardItem, CardRow, CardServices  # noqa: E402
from bazzite_scheduler.ui.model.canvas import (  # noqa: E402
    CanvasModel,
    CardStatus,
    CardView,
    insert_index,
    move_index,
)
from bazzite_scheduler.ui.model.document import (  # noqa: E402
    DuplicateAction,
    MoveAction,
    RemoveAction,
    SetSetting,
    SetSwitch,
    WorkflowDocument,
)
from bazzite_scheduler.ui.model.run_session import ACTIVE, UiRunState  # noqa: E402
from bazzite_scheduler.ui.setting_rows import RowContext  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext, support_for  # noqa: E402

if TYPE_CHECKING:
    from bazzite_scheduler.ui.desktop_header_parts import DesktopHeader
    from bazzite_scheduler.ui.event_header import EventHeader
    from bazzite_scheduler.ui.folder_header import FolderHeader
    from bazzite_scheduler.ui.schedule_header import ScheduleHeader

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
        on_removed: Callable[[str], None] = lambda _title: None,
        show_in_library: Callable[[str], None] = lambda _definition: None,
    ) -> None:
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.set_name("canvas")
        self.model = model
        self.document = document
        self._add_at = add_at
        self._on_removed = on_removed
        self._show_in_library = show_in_library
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
            select=model.select,
            remove=self.remove,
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
        self._context = context
        self._header_type: WorkflowType | None = None
        self._rebuild_header()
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
        self._add_card_actions()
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
        source = Gtk.DragSource(actions=Gdk.DragAction.COPY)
        source.connect(
            "prepare",
            lambda _s, _x, _y, i=item.action_id: (
                None if self.document.read_only else drag_content(CardDrag(i))
            ),
        )
        row.header.add_controller(source)
        return row

    # Card commands (FR-035 to FR-040): the `card` action group acts on the selected card

    def _add_card_actions(self) -> None:
        group = Gio.SimpleActionGroup()
        self.card_actions: dict[str, Gio.SimpleAction] = {}

        def add(name: str, call: Callable[[CardView], object]) -> None:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_: self._act(call))
            group.add_action(action)
            self.card_actions[name] = action

        add("rename", lambda v: self.rows[v.action_id].start_rename())
        add("duplicate", lambda v: self._duplicate(v.action_id))
        add(
            "toggle-disabled",
            lambda v: self.edit(SetSwitch(v.action_id, "disabled", not v.disabled)),
        )
        add("move-up", lambda v: self.edit(MoveAction(v.action_id, v.position - 2)))
        add("move-down", lambda v: self.edit(MoveAction(v.action_id, v.position)))
        add("show-in-library", lambda v: self._show_definition(v.action_id))
        add("remove", lambda v: self.remove(v.action_id))
        ignore = Gio.SimpleAction.new_stateful(
            "toggle-ignore-input", None, GLib.Variant.new_boolean(False)
        )
        ignore.connect(
            "change-state",
            lambda _a, value: self._act(
                lambda v: self.edit(
                    SetSwitch(v.action_id, "ignore_input", value.get_boolean())
                )
            ),
        )
        group.add_action(ignore)
        self.card_actions["toggle-ignore-input"] = ignore
        self.insert_action_group("card", group)

        controller = Gtk.ShortcutController(
            scope=Gtk.ShortcutScope.LOCAL, propagation_phase=Gtk.PropagationPhase.BUBBLE
        )
        for keys, name in (
            ("Delete", "remove"),
            ("F2", "rename"),
            ("<Control>d", "duplicate"),
            ("<Alt>Up", "move-up"),
            ("<Alt>Down", "move-down"),
        ):
            controller.add_shortcut(
                Gtk.Shortcut(
                    trigger=Gtk.ShortcutTrigger.parse_string(keys),
                    action=Gtk.CallbackAction.new(self._shortcut, name),
                )
            )
        self.cards.add_controller(controller)

    def _shortcut(self, _widget: Gtk.Widget, _args: object, name: str) -> bool:
        """Bubble-phase shortcut: a text field that handled the key never gets here; True only when the command is on."""
        action = self.card_actions[name]
        if not action.get_enabled():
            return False
        action.activate(None)
        return True

    def selected_view(self, cards: Sequence[CardView] | None = None) -> CardView | None:
        selected = self.model.selected
        for view in cards if cards is not None else self.model.cards:
            if view.action_id == selected:
                return view
        return None

    def _act(self, call: Callable[[CardView], object]) -> None:
        view = self.selected_view()
        if view is not None:
            call(view)

    def _update_card_actions(self, views: Sequence[CardView]) -> None:
        view = self.selected_view(views)
        editable = view is not None and not self.document.read_only
        enabled = {
            "rename": editable,
            "duplicate": editable,
            "toggle-disabled": editable,
            "toggle-ignore-input": editable and bool(view and view.accepts_input),
            "move-up": editable and bool(view and view.position > 1),
            "move-down": editable and bool(view and view.position < view.total),
            "show-in-library": view is not None and not view.unknown,
            "remove": editable,
        }
        for name, on in enabled.items():
            self.card_actions[name].set_enabled(on)
        self.card_actions["toggle-ignore-input"].set_state(
            GLib.Variant.new_boolean(bool(view and view.ignore_input))
        )

    def _duplicate(self, action_id: str) -> None:
        edit = DuplicateAction(action_id)
        if self.edit(edit):
            self.model.select(edit.new_id)
            GLib.idle_add(self._reveal_later, edit.new_id)

    def _show_definition(self, action_id: str) -> None:
        action = self._action(action_id)
        if action is not None:
            self._show_in_library(action.definition)

    def remove(self, action_id: str) -> None:
        """Remove a card and select the one that takes its place; the editor offers Undo (FR-039)."""
        ids = [a.id for a in self.document.workflow.actions]
        view = next((v for v in self.model.cards if v.action_id == action_id), None)
        if view is None or not self.edit(RemoveAction(action_id)):
            return
        rest = [i for i in ids if i != action_id]
        if self.model.selected == action_id:
            at = ids.index(action_id)
            self.model.select(rest[min(at, len(rest) - 1)] if rest else None)
        self._on_removed(view.title)

    def _rebuild_header(self) -> None:
        """Show the header of the workflow's type; a change of type (or its undo) swaps it."""
        workflow_type = self.document.workflow.type
        if workflow_type == self._header_type:
            if (
                workflow_type is WorkflowType.EVENT
                and (event := self.event_header()) is not None
            ):
                event.refresh()
            elif (header := self.desktop_header()) is not None:
                header.refresh()
            return
        self._header_type = workflow_type
        scheduled = self.schedule_header()
        if scheduled is not None:
            scheduled.close()
        while (child := self.header_slot.get_first_child()) is not None:
            self.header_slot.remove(child)
        support = support_for(workflow_type)
        if support and support.header:
            self.header_slot.append(support.header(self._context))

    def desktop_header(self) -> DesktopHeader | None:
        if self._header_type not in {
            WorkflowType.QUICK_ACTION,
            WorkflowType.APPLICATION,
        }:
            return None
        from bazzite_scheduler.ui.desktop_header_parts import DesktopHeader

        child = self.header_slot.get_first_child()
        return child if isinstance(child, DesktopHeader) else None

    def schedule_header(self) -> ScheduleHeader | None:
        child = self.header_slot.get_first_child()
        if child is None:
            return None
        from bazzite_scheduler.ui.schedule_header import ScheduleHeader

        return child if isinstance(child, ScheduleHeader) else None

    def event_header(self) -> EventHeader | None:
        child = self.header_slot.get_first_child()
        if child is None or self._header_type is not WorkflowType.EVENT:
            return None
        from bazzite_scheduler.ui.event_header import EventHeader

        return child if isinstance(child, EventHeader) else None

    def folder_header(self) -> FolderHeader | None:
        child = self.header_slot.get_first_child()
        if child is None or self._header_type is not WorkflowType.FOLDER_ACTION:
            return None
        from bazzite_scheduler.ui.folder_header import FolderHeader

        return child if isinstance(child, FolderHeader) else None

    def refresh(self) -> None:
        """Bring the list store and every card to the model; the store is spliced only where the cards differ (R4)."""
        self._rebuild_header()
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
        self._update_card_actions(views)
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
        if isinstance(value, CardDrag):
            ids = [a.id for a in self.document.workflow.actions]
            if value.action_id not in ids:
                return False
            source = ids.index(value.action_id)
            target = move_index(source, index)
            if target != source and not self.edit(MoveAction(value.action_id, target)):
                return False
            self.model.select(value.action_id)
            return True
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
