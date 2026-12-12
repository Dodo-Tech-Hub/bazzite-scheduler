"""The `editor` navigation page: header bar, library, canvas, bottom pane, and status line.

The save failed banner shows while the last save failed (FR-062).
"""

from collections.abc import Callable, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from bazzite_scheduler import triggers  # noqa: E402
from bazzite_scheduler.engine.checks import check  # noqa: E402
from bazzite_scheduler.engine.model import RunRecord, Trust, Workflow  # noqa: E402
from bazzite_scheduler.engine.registry import Registry  # noqa: E402
from bazzite_scheduler.storage.preferences import EditorPreferences  # noqa: E402
from bazzite_scheduler.storage.workflows import (  # noqa: E402
    WorkflowLoadError,
    WorkflowNotFound,
)
from bazzite_scheduler.ui.autosave import Autosave  # noqa: E402
from bazzite_scheduler.ui.canvas import Canvas  # noqa: E402
from bazzite_scheduler.ui.library_pane import LibraryPane  # noqa: E402
from bazzite_scheduler.ui.log_pane import LogPane  # noqa: E402
from bazzite_scheduler.ui.model.canvas import CanvasModel, CardStatus  # noqa: E402
from bazzite_scheduler.ui.model.document import (  # noqa: E402
    AddAction,
    RenameWorkflow,
    WorkflowDocument,
)
from bazzite_scheduler.ui.model.library import LibraryModel  # noqa: E402
from bazzite_scheduler.ui.model.review import build_review  # noqa: E402
from bazzite_scheduler.ui.model.run_session import (  # noqa: E402
    RunOrigin,
    RunSession,
    UiRunState,
)
from bazzite_scheduler.ui.model.variables import VariablesModel  # noqa: E402
from bazzite_scheduler.ui.review_dialog import ReviewDialog  # noqa: E402
from bazzite_scheduler.ui.run_bridge import RunBridge  # noqa: E402
from bazzite_scheduler.ui.run_dialogs import ShowWhenRunDialog  # noqa: E402
from bazzite_scheduler.ui.run_history import RunHistory  # noqa: E402
from bazzite_scheduler.ui.setting_rows import insert_into_last_focused  # noqa: E402
from bazzite_scheduler.ui.status_line import StatusBar  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext, type_title  # noqa: E402
from bazzite_scheduler.ui.variables_pane import VariablesPane  # noqa: E402

PREFS_DELAY_MS = 400
MERGE_REST_MS = 1000
UNTRUSTED_TEXT = "This workflow came from a file. Review what it does before it runs."
MENU = (
    (("New Workflow", "app.new"), ("Import", "app.import"), ("Export", "win.export")),
    (("Change Type", "win.change-type"), ("Show Log Pane", "win.toggle-bottom-pane")),
    (
        ("Repair Schedules", "app.repair-schedules"),
        ("Remove All Schedules", "app.remove-all-schedules"),
    ),
    (("Keyboard Shortcuts", "app.shortcuts"), ("About Bazzite Scheduler", "app.about")),
)


def main_menu() -> Gio.Menu:
    """The editor's main menu (FR-017); items whose action does not exist yet stay disabled."""
    menu = Gio.Menu()
    for section in MENU:
        part = Gio.Menu()
        for label, action in section:
            part.append(label, action)
        menu.append_section(None, part)
    return menu


def _button(icon: str, label: str, action: str, css: str | None = None) -> Gtk.Button:
    button = Gtk.Button(
        child=Adw.ButtonContent(icon_name=icon, label=label), action_name=action
    )
    button.set_tooltip_text(label)
    button.update_property([Gtk.AccessibleProperty.LABEL], [label])
    if css:
        button.add_css_class(css)
    return button


class EditorPage(Adw.NavigationPage):
    def __init__(
        self,
        document: WorkflowDocument,
        autosave: Autosave,
        registry: Registry,
        prefs: EditorPreferences,
        update_prefs: Callable[..., None],
        workflow_choices: Callable[[], Sequence[tuple[str, str]]],
        bridge: RunBridge,
        list_records: Callable[[], list[RunRecord]],
        collapsed: set[str] | None = None,
        selected: str | None = None,
    ) -> None:
        # No page tag: a popped page lingers a moment, and a second page with the tag "editor" would clash.
        super().__init__(title=document.workflow.name)
        self.set_name("editor")
        self.document = document
        self.autosave = autosave
        self.registry = registry
        self._update_prefs = update_prefs
        self._prefs_timer = 0
        self.bridge = bridge
        self.session: RunSession = bridge.session(document.workflow.id)
        # The window resyncs its win.run, win.step, win.stop, and win.copy-log actions through this.
        self.run_state_changed: Callable[[], None] = lambda: None
        self.model = CanvasModel(document, registry, self.session, triggers.TYPE_RULES)
        self.model.collapsed = set(collapsed or ())
        self.model.selected = selected
        self.library_model = LibraryModel(
            registry, prefs.library_category, lambda: document.workflow.variables
        )
        self.variables_model = VariablesModel(document, registry, triggers.TYPE_RULES)
        self.context = EditorContext(document, registry, document.apply)
        self._category = self.library_model.category
        self._merge_timer = 0
        self.review_dialog: ReviewDialog | None = None
        self.question_dialog: ShowWhenRunDialog | None = None
        self._workflow_choices = workflow_choices

        view = Adw.ToolbarView()
        header = Adw.HeaderBar(show_back_button=False)
        back = Gtk.Button(icon_name="go-previous-symbolic", action_name="win.back")
        back.update_property([Gtk.AccessibleProperty.LABEL], ["Back to Workflows"])
        self.library_toggle = Gtk.ToggleButton(
            icon_name="sidebar-show-symbolic", active=prefs.library_shown
        )
        self.library_toggle.update_property(
            [Gtk.AccessibleProperty.LABEL], ["Show Library"]
        )
        self.library_toggle.set_tooltip_text("Show Library")
        self.library_toggle.connect("toggled", self._library_toggled)
        header.pack_start(back)
        header.pack_start(self.library_toggle)
        self.menu_button = Gtk.MenuButton(
            icon_name="open-menu-symbolic", menu_model=main_menu(), primary=True
        )
        self.menu_button.set_name("main-menu")
        self.menu_button.update_property([Gtk.AccessibleProperty.LABEL], ["Main Menu"])
        self.run_button = _button(
            "media-playback-start-symbolic", "Run", "win.run", "suggested-action"
        )
        self.step_button = _button("media-skip-forward-symbolic", "Step", "win.step")
        self.stop_button = _button("media-playback-stop-symbolic", "Stop", "win.stop")
        for name, button in (
            ("run", self.run_button),
            ("step", self.step_button),
            ("stop", self.stop_button),
        ):
            button.set_name(f"{name}-button")
        # pack_end adds right to left: Run ends up last.
        for widget in (
            self.menu_button,
            self.stop_button,
            self.step_button,
            self.run_button,
        ):
            header.pack_end(widget)
        self.name_label = Gtk.EditableLabel(text=document.workflow.name)
        self.name_label.set_name("workflow-name")
        self.name_label.update_property(
            [Gtk.AccessibleProperty.LABEL], ["Workflow Name"]
        )
        self.name_label.connect("notify::editing", self._name_editing)
        self.type_label = Gtk.Label(
            label=type_title(document.workflow.type), css_classes=["dim-label"]
        )
        title = Gtk.Box(spacing=8)
        title.append(self.name_label)
        title.append(self.type_label)
        header.set_title_widget(title)
        view.add_top_bar(header)
        self.banner = Adw.Banner(
            title=UNTRUSTED_TEXT,
            use_markup=False,
            button_label="Review",
            action_name="win.review",
        )
        self.banner.set_name("untrusted-banner")
        view.add_top_bar(self.banner)
        self.save_banner = Adw.Banner(
            title="", button_label="Try Again", use_markup=False
        )
        self.save_banner.set_name("save-error-banner")
        self.save_banner.connect("button-clicked", lambda _b: self.autosave.flush())
        view.add_top_bar(self.save_banner)

        self.library = LibraryPane(
            self.library_model,
            self.add_action,
            lambda expanded: update_prefs(description_expanded=expanded),
            prefs.description_expanded,
            self.insert_variable,
        )
        self.canvas = Canvas(
            self.model,
            document,
            self.context,
            workflow_choices,
            self.add_action_at,
            self._removed,
            self.show_in_library,
        )
        self.log_pane = LogPane(self.session, list_records)
        self.bottom_stack = Adw.ViewStack()
        self.bottom_stack.set_name("bottom-stack")
        self.bottom_stack.add_titled(self.log_pane, "log", "Log")
        self.history_pane = RunHistory(list_records, self.show_run)
        self.bottom_stack.add_titled(self.history_pane, "history", "History")
        self.variables_pane = VariablesPane(self.variables_model)
        self.bottom_stack.add_titled(self.variables_pane, "variables", "Variables")
        self.bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.bottom.set_name("bottom-pane")
        self.bottom.append(
            Adw.InlineViewSwitcher(
                stack=self.bottom_stack,
                margin_top=6,
                margin_start=6,
                halign=Gtk.Align.START,
            )
        )
        self.bottom.append(self.bottom_stack)
        self.bottom.set_visible(prefs.bottom_pane_shown)
        self._bottom_height: int | None = prefs.bottom_pane_height
        self._bottom_timer = 0
        self.canvas_paned = Gtk.Paned(
            orientation=Gtk.Orientation.VERTICAL,
            start_child=self.canvas,
            end_child=self.bottom,
            resize_start_child=True,
            resize_end_child=False,
            shrink_start_child=False,
            shrink_end_child=True,
        )
        self.canvas_paned.set_name("canvas-paned")
        self.canvas_paned.connect("notify::position", self._bottom_position_changed)
        self.canvas_paned.connect("notify::height", self._apply_bottom_height)
        self.status = StatusBar(
            self.set_bottom_pane_shown, self.show_first_warning, prefs.bottom_pane_shown
        )
        view.set_content(self.canvas_paned)
        view.add_bottom_bar(self.status)

        # Wide layout: library and content side by side; the narrow layout (R3) shows the library as an overlay sidebar.
        self.library_slot = Adw.LayoutSlot.new("library")
        self.content_slot = Adw.LayoutSlot.new("content")
        self.paned = Gtk.Paned(
            orientation=Gtk.Orientation.HORIZONTAL,
            start_child=self.library_slot,
            end_child=self.content_slot,
            resize_start_child=False,
            shrink_start_child=False,
            shrink_end_child=False,
            position=prefs.library_width,
        )
        self.paned.set_name("editor-paned")
        self._prefs_library_shown = prefs.library_shown
        self.library_slot.set_visible(prefs.library_shown)
        self.library.set_visible(prefs.library_shown)
        self.paned.connect("notify::position", self._position_changed)
        self.multi_layout = Adw.MultiLayoutView()
        self.multi_layout.set_name("multi-layout")
        self.multi_layout.add_layout(Adw.Layout(content=self.paned, name="wide"))
        self.split = Adw.OverlaySplitView(
            sidebar=Adw.LayoutSlot.new("library"),
            content=Adw.LayoutSlot.new("content"),
            collapsed=True,
            show_sidebar=False,
            min_sidebar_width=280,
            max_sidebar_width=360,
            sidebar_width_fraction=0.7,
        )
        self.split.set_name("editor-split")
        self.split.connect("notify::show-sidebar", self._sidebar_changed)
        self.multi_layout.add_layout(Adw.Layout(content=self.split, name="narrow"))
        self.narrow = False
        self.short = False
        self._bottom_pref = prefs.bottom_pane_shown
        self.multi_layout.set_child("library", self.library)
        self.multi_layout.set_child("content", view)
        self.multi_layout.set_layout_name("wide")
        self.set_child(self.multi_layout)
        self._unsubscribes = [self.session.watch(document)]
        self._unsubscribes.append(document.subscribe(self._document_changed))
        self._unsubscribes.append(document.subscribe_edits(self._restart_merge_rest))
        self._unsubscribes.append(document.subscribe_edits(self._variables_changed))
        self._unsubscribes.append(
            self.variables_model.subscribe(self.variables_pane.refresh)
        )
        self._unsubscribes.append(self.session.subscribe(self._session_changed))
        self.library_model.subscribe(self._library_changed)
        self._last_state = self.session.state
        self._failed_announced: str | None = None
        self._session_changed()
        # A question that arrived while no page existed is shown once the page is in a window.
        self.connect("notify::root", lambda *_: self._sync_question())
        self.banner.set_revealed(document.workflow.trust is Trust.UNTRUSTED)
        autosave.on_reloaded = self._reloaded
        self._update_save_banner()

    def _reloaded(self) -> None:
        """The file changed elsewhere and was loaded again; the history is empty (R10)."""
        self._variables_changed()
        self._say("Workflow changed on disk and was reloaded")

    def _update_save_banner(self) -> None:
        error = self.document.save_error
        if error:
            self.save_banner.set_title(f"Changes could not be saved: {error}")
        self.save_banner.set_revealed(bool(error))

    def _library_changed(self) -> None:
        # Only a picked category is remembered, not the All Actions a search switches to.
        model = self.library_model
        if not model.query.strip() and model.category != self._category:
            self._category = model.category
            self._update_prefs(library_category=model.category)

    def _variables_changed(self) -> None:
        self.variables_pane.refresh()
        self.library.refresh()

    def insert_variable(self, token: str) -> bool:
        """`${name}` into the text setting that had the focus last (US6.3); says so when there is none."""
        if insert_into_last_focused(token):
            return True
        self._say("Click a text setting first, then insert the variable.")
        return False

    # Header

    def _document_changed(self) -> None:
        self.variables_pane.set_editable(not self.document.read_only)
        if (header := self.canvas.schedule_header()) is not None:
            header.refresh()
        if (folder := self.canvas.folder_header()) is not None:
            folder.refresh()
        self._refresh_status()
        self.banner.set_revealed(self.document.workflow.trust is Trust.UNTRUSTED)
        self._update_save_banner()
        self.run_state_changed()
        name = self.document.workflow.name
        self.set_title(name)
        self.type_label.set_label(type_title(self.document.workflow.type))
        if not self.name_label.get_editing() and self.name_label.get_text() != name:
            self.name_label.set_text(name)

    def _name_editing(
        self, label: Gtk.EditableLabel, _pspec: GObject.ParamSpec
    ) -> None:
        if not label.get_editing():
            self.document.apply(RenameWorkflow(label.get_text()))
            self.document.end_merge()
            label.set_text(self.document.workflow.name)

    def focus_name(self) -> None:
        """Put the cursor in the name field (a new workflow)."""
        self.name_label.start_editing()

    # Library visibility and width (FR-024)

    @property
    def library_shown(self) -> bool:
        if self.narrow:
            return bool(self.split.get_show_sidebar())
        return bool(self.library.get_visible())

    def set_library_shown(self, shown: bool) -> None:
        self.library_toggle.set_active(shown)

    def toggle_library(self) -> None:
        self.set_library_shown(not self.library_shown)

    def _library_toggled(self, toggle: Gtk.ToggleButton) -> None:
        shown = toggle.get_active()
        if self.narrow:
            self.split.set_show_sidebar(shown)
            return
        self._prefs_library_shown = shown
        self.library_slot.set_visible(shown)
        self.library.set_visible(shown)
        self._update_prefs(library_shown=shown)

    def _sidebar_changed(self, *_args: object) -> None:
        """The overlay sidebar closed itself (Escape, a click outside): keep the toggle in step."""
        if self.narrow:
            self.library_toggle.set_active(self.split.get_show_sidebar())

    def set_narrow(self, narrow: bool) -> None:
        """Switch between the wide Paned layout and the overlay sidebar layout (FR-071); the library starts hidden when narrow."""
        if narrow == self.narrow:
            return
        self.narrow = narrow
        # ponytail: the narrow layout's library toggle is not saved to the preferences, save it as a second preference if people ask to keep it open when narrow.
        # Step and Stop drop their labels so the header bar fits 600 px (FR-071); the tooltip and accessible name stay.
        for button, label in ((self.step_button, "Step"), (self.stop_button, "Stop")):
            button.get_child().set_label("" if narrow else label)
        if narrow:
            self.library.set_visible(True)
            self.split.set_show_sidebar(False)
            self.multi_layout.set_layout_name("narrow")
            self.library_toggle.set_active(False)
        else:
            self.split.set_show_sidebar(False)
            self.multi_layout.set_layout_name("wide")
            shown = self._prefs_library_shown
            self.library.set_visible(shown)
            self.library_slot.set_visible(shown)
            self.library_toggle.set_active(shown)

    def set_short(self, short: bool) -> None:
        """A window too short for canvas and bottom pane collapses the pane to the status line (FR-072)."""
        if short == self.short:
            return
        self.short = short
        self.bottom.set_visible(self._bottom_pref and not short)
        self.status.set_bottom_pane_shown(bool(self.bottom.get_visible()))

    def open_search(self) -> None:
        """Ctrl+F: show the library when it is hidden, then focus its search (FR-071)."""
        if not self.library_shown:
            self.set_library_shown(True)
        self.library.focus_search()

    def _position_changed(self, *_args: object) -> None:
        if self.narrow or not self.library_shown:
            return
        if self._prefs_timer:
            GLib.source_remove(self._prefs_timer)
        self._prefs_timer = GLib.timeout_add(PREFS_DELAY_MS, self._save_width)

    def _save_width(self) -> bool:
        self._prefs_timer = 0
        self._update_prefs(library_width=self.paned.get_position())
        return False

    # Bottom pane (FR-043)

    @property
    def bottom_pane_shown(self) -> bool:
        return bool(self.bottom.get_visible())

    def set_bottom_pane_shown(self, shown: bool) -> None:
        if shown != self._bottom_pref or shown != self.bottom.get_visible():
            self._bottom_pref = shown
            self.bottom.set_visible(shown)
            self._update_prefs(bottom_pane_shown=shown)
        self.status.set_bottom_pane_shown(shown)

    def toggle_bottom_pane(self) -> None:
        self.set_bottom_pane_shown(not self.bottom_pane_shown)

    def _apply_bottom_height(self, *_args: object) -> None:
        """Place the divider so the bottom pane has its remembered height (once the paned has a size)."""
        height = self.canvas_paned.get_height()
        if height > 0 and self._bottom_height is not None:
            self.canvas_paned.set_position(max(0, height - self._bottom_height))
            self._bottom_height = None

    def _bottom_position_changed(self, *_args: object) -> None:
        if self._bottom_height is not None or not self.bottom_pane_shown:
            return
        if self._bottom_timer:
            GLib.source_remove(self._bottom_timer)
        self._bottom_timer = GLib.timeout_add(PREFS_DELAY_MS, self._save_bottom_height)

    def _save_bottom_height(self) -> bool:
        self._bottom_timer = 0
        height = self.canvas_paned.get_height() - self.canvas_paned.get_position()
        if height > 0:
            self._update_prefs(bottom_pane_height=height)
        return False

    # Running (FR-016, FR-049, FR-050)

    def run(self) -> None:
        """Run, or resume a paused run."""
        if self.session.state is UiRunState.PAUSED:
            self.bridge.resume(self.document.workflow.id)
        else:
            self._begin(step=False)

    def step(self) -> None:
        """Step: pause after the current action, run one action while paused, or start paused (FR-052)."""
        if self.session.state in (UiRunState.RUNNING, UiRunState.PAUSED):
            self.bridge.step(self.document.workflow.id)
        else:
            self._begin(step=True)

    def stop(self) -> None:
        workflow_id = self.document.workflow.id
        session = self.session
        if (
            session.origin is RunOrigin.ELSEWHERE
            and session.state is not UiRunState.IDLE
        ):
            self.bridge.stop_elsewhere(workflow_id)
        else:
            self.bridge.stop(workflow_id)

    def _begin(self, step: bool) -> None:
        if not self.autosave.flush():
            self._say("The workflow could not be saved, so it was not run.")
            return
        if self.document.workflow.trust is Trust.UNTRUSTED:
            self.review(run=True, step=step)
            return
        issues = [
            i
            for i in check(self.document.workflow, self.registry, triggers.TYPE_RULES)
            if i.blocks_run
        ]
        if issues:
            self._blocked(issues[0].message)
            return
        self.bridge.start(self.document.workflow.id, step=step)

    # Review (FR-056 to FR-060): trust is only ever granted by the Trust button of the review dialog

    @property
    def untrusted(self) -> bool:
        return self.document.workflow.trust is Trust.UNTRUSTED

    def review(self, run: bool = False, step: bool = False) -> None:
        """Open the review dialog; Trust and Run starts the run, Trust only marks the workflow trusted (FR-059)."""
        if self.review_dialog is not None or not self.untrusted:
            return
        if not self.autosave.flush():
            self._say("The workflow could not be saved, so it was not reviewed.")
            return
        view = build_review(self.document.workflow, self.registry, triggers.TYPE_RULES)
        # Trust applies to exactly what the dialog shows, not to whatever is saved when the button is pressed.
        reviewed = self.document.saved
        dialog = ReviewDialog(
            view,
            self.document.workflow.name,
            "Trust and Run" if run else "Trust",
            lambda: self._trust(reviewed, run, step),
        )
        dialog.connect("closed", lambda _d: setattr(self, "review_dialog", None))
        self.review_dialog = dialog
        dialog.present(self)

    def _trust(self, reviewed: Workflow, run: bool, step: bool) -> None:
        try:
            stored = self.bridge.trust(reviewed.id, reviewed)
        except (WorkflowLoadError, WorkflowNotFound, OSError, ValueError) as error:
            self._say(f"The workflow was not trusted: {error}")
            return
        # Take the new trust into the open workflow and every undo step, so a later save or undo cannot write the old one back.
        self.document.merge_external(stored)
        # Undo across the trust point would restore unreviewed content that stays trusted, so the history goes.
        self.document.clear_history()
        self._say("Workflow trusted")
        if run:
            self._begin(step)

    def _blocked(self, message: str) -> None:
        """Show the first problem card and say what is wrong (FR-050)."""
        index = self.model.first_problem()
        cards = self.model.cards
        if index is not None:
            self.model.select(cards[index].action_id)
            GLib.idle_add(self._reveal, cards[index].action_id)
        self._say(f"Not run. {message}")

    def _say(self, text: str) -> None:
        window = self.get_root()
        toast = getattr(window, "toast", None)
        if toast is not None:
            toast(text)

    def _announce(self, text: str) -> None:
        announce = getattr(self.get_root(), "announce", None)
        if announce is not None:
            announce(text)

    def show_first_warning(self) -> None:
        """Select and scroll to the first card with a warning (FR-048)."""
        for card in self.model.cards:
            if card.warnings:
                self.model.select(card.action_id)
                GLib.idle_add(self._reveal, card.action_id)
                return

    def _session_changed(self) -> None:
        session = self.session
        # The canvas is read-only for as long as a run holds the workflow (FR-051).
        self.document.set_read_only(not session.buttons().editable)
        self._refresh_status()
        self.log_pane.refresh()
        self.history_pane.refresh()
        self._sync_question()
        self._announce_changes()
        self.run_state_changed()

    def _sync_question(self) -> None:
        """Open the Show when run dialog for a pending question and close it when the run is over (FR-053)."""
        pending = self.session.pending_question
        if pending is None:
            if self.question_dialog is not None:
                self.question_dialog.close_for_run_end()
                self.question_dialog = None
            return
        if self.question_dialog is not None or self.get_root() is None:
            return
        cards = self.model.cards
        title = cards[pending.index].title if pending.index < len(cards) else "Action"
        workflow_id = self.document.workflow.id
        dialog = ShowWhenRunDialog(
            title,
            pending,
            lambda: [v.name for v in self.document.workflow.variables],
            lambda: [(i, n) for i, n in self._workflow_choices() if i != workflow_id],
            lambda values: self.bridge.answer_show_when_run(workflow_id, values),
        )
        dialog.connect("closed", lambda _d: setattr(self, "question_dialog", None))
        self.question_dialog = dialog
        dialog.present(self)

    def _refresh_status(self) -> None:
        session = self.session
        active = session.state not in (UiRunState.IDLE, UiRunState.STARTING)
        done = sum(1 for a in session.per_action.values() if a.outcome is not None)
        progress = done / session.total if active and session.total else None
        self.status.update(session.status_line(self.model.warning_count), progress)

    def _announce_changes(self) -> None:
        """Run started, paused, and a failed card are announced; the finished result is announced by the window (FR-054)."""
        state, previous = self.session.state, self._last_state
        self._last_state = state
        if state is not previous:
            if state is UiRunState.RUNNING and previous in (
                UiRunState.IDLE,
                UiRunState.STARTING,
            ):
                self._announce("Run started")
            elif state is UiRunState.PAUSED:
                self._announce("Workflow paused")
        failed = next(
            (c for c in self.model.cards if c.status is CardStatus.FAILED and c.error),
            None,
        )
        if failed is None:
            self._failed_announced = None
        elif failed.action_id != self._failed_announced:
            self._failed_announced = failed.action_id
            self._announce(f"{failed.title} failed: {failed.error}")

    def show_run(self, run_id: str) -> None:
        """Show that run's log (a notification button)."""
        self.log_pane.show_run(run_id)
        self.bottom_stack.set_visible_child_name("log")
        self.set_bottom_pane_shown(True)

    def shown_log_text(self) -> str:
        return self.log_pane.shown_text()

    def copy_log(self) -> None:
        self.log_pane.copy()

    @property
    def can_copy_log(self) -> bool:
        return bool(self.log_pane.shown_rows())

    # Undo, redo, and removing (FR-039, FR-063)

    def undo(self) -> None:
        self.document.undo()

    def redo(self) -> None:
        self.document.redo()

    @property
    def can_undo(self) -> bool:
        return self.document.can_undo and not self.document.read_only

    @property
    def can_redo(self) -> bool:
        return self.document.can_redo and not self.document.read_only

    def _restart_merge_rest(self) -> None:
        """One second without an edit ends a merged typing run (FR-063)."""
        if self._merge_timer:
            GLib.source_remove(self._merge_timer)
        self._merge_timer = GLib.timeout_add(MERGE_REST_MS, self._merge_rested)

    def _merge_rested(self) -> bool:
        self._merge_timer = 0
        self.document.end_merge()
        return False

    def end_merge(self) -> None:
        """The focus moved: the next edit is a new undo step."""
        self.document.end_merge()

    def _removed(self, title: str) -> None:
        offer = getattr(self.get_root(), "toast_with_undo", None)
        if offer is not None:
            offer(f"Removed {title}")

    def show_in_library(self, definition_id: str) -> None:
        """Select the card's action in the library, showing the library when hidden (FR-040)."""
        self.set_library_shown(True)
        self.library.show_action(definition_id)

    # Adding actions (FR-023)

    def add_action(self, definition_id: str) -> bool:
        """Add after the selected card, or at the end, and select the new card."""
        return self.add_action_at(definition_id, self.model.insertion_index())

    def add_action_at(self, definition_id: str, index: int) -> bool:
        edit = AddAction(definition_id, index)
        if not self.document.apply(edit):
            return False
        self.model.select(edit.action_id)
        GLib.idle_add(self._reveal, edit.action_id)
        if self.narrow:
            self.split.set_show_sidebar(False)
        return True

    def _reveal(self, action_id: str) -> bool:
        self.canvas.reveal(action_id)
        return False

    def close(self) -> None:
        """Save what is pending and stop watching the document."""
        if self._prefs_timer:
            GLib.source_remove(self._prefs_timer)
            self._prefs_timer = 0
            self._save_width()
        if self._bottom_timer:
            GLib.source_remove(self._bottom_timer)
            self._bottom_timer = 0
            self._save_bottom_height()
        if self._merge_timer:
            GLib.source_remove(self._merge_timer)
            self._merge_timer = 0
        for unsubscribe in self._unsubscribes:
            unsubscribe()
        if (header := self.canvas.schedule_header()) is not None:
            header.close()
        self.model.close()
        self.autosave.close()


__all__ = ["EditorPage"]
