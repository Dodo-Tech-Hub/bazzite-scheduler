"""The main window: toast overlay, navigation view, remembered size, and screen reader announcements."""

import contextlib
import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from importlib import resources
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from bazzite_scheduler.engine.launch import StopResult  # noqa: E402
from bazzite_scheduler.engine.model import RunRecord, Trust, Workflow, WorkflowType  # noqa: E402
from bazzite_scheduler.engine.registry import Registry  # noqa: E402
from bazzite_scheduler.storage import preferences  # noqa: E402
from bazzite_scheduler.storage.preferences import EditorPreferences  # noqa: E402
from bazzite_scheduler.storage.workflows import (  # noqa: E402
    StoredWorkflow,
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.triggers import SyncProblem  # noqa: E402
from bazzite_scheduler.triggers.unit_sync import WorkflowStatus  # noqa: E402
from bazzite_scheduler.ui.autosave import Autosave  # noqa: E402
from bazzite_scheduler.ui.editor_page import EditorPage  # noqa: E402
from bazzite_scheduler.ui.model.document import (  # noqa: E402
    UNTITLED,
    ChangeType,
    RenameWorkflow,
    WorkflowDocument,
    trigger_defaults,
)
from bazzite_scheduler.ui.model.run_history import run_trigger_label  # noqa: E402
from bazzite_scheduler.ui.model.run_session import RunOrigin, UiRunState  # noqa: E402
from bazzite_scheduler.ui.run_bridge import Poller, RunBridge  # noqa: E402
from bazzite_scheduler.ui.start_page import RowCallbacks, StartPage  # noqa: E402
from bazzite_scheduler.ui.type_picker import TypePicker  # noqa: E402
from bazzite_scheduler.ui.types import TYPES, type_title  # noqa: E402

# Every shortcut of FR-066 as (section, title, GTK accelerator); the editor's card shortcuts live on the canvas.
RAW_EXPORT_TEXT = "Raw file exported. It may contain secret values in plain text."
SHORTCUTS = (
    (
        "Workflows",
        (
            ("New Workflow", "<Control>n"),
            ("Import", "<Control>o"),
            ("Back to Workflows", "<Alt>Left"),
            ("Keyboard Shortcuts", "<Control>question"),
        ),
    ),
    (
        "Editor",
        (
            ("Search Library", "<Control>f"),
            ("Show or Hide Library", "F9"),
            ("Show or Hide Log Pane", "<Control>j"),
            ("Run", "<Control>r"),
            ("Step", "<Control><Shift>r"),
            ("Stop", "<Control>period"),
            ("Undo", "<Control>z"),
            ("Redo", "<Control><Shift>z"),
        ),
    ),
    (
        "Cards",
        (
            ("Duplicate Card", "<Control>d"),
            ("Remove Card", "Delete"),
            ("Move Card Up", "<Alt>Up"),
            ("Move Card Down", "<Alt>Down"),
            ("Rename Card", "F2"),
        ),
    ),
)

_css_loaded = False


def load_css() -> None:
    """Add the app stylesheet to the display once."""
    global _css_loaded
    display = Gdk.Display.get_default()
    if _css_loaded or display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(
        resources.files("bazzite_scheduler").joinpath("ui/style.css").read_text("utf-8")
    )
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    _css_loaded = True


class MainWindow(Adw.ApplicationWindow):
    # Two properties the breakpoints set; the open editor follows them. Setters (not only signals) let Adw count the narrow layout when it works out the smallest window size.
    narrow = GObject.Property(type=bool, default=False)
    short = GObject.Property(type=bool, default=False)

    def __init__(
        self,
        application: Adw.Application,
        prefs: EditorPreferences,
        list_workflows: Callable[[], list[StoredWorkflow]],
        active: Callable[[str], str | None],
        latest: Callable[[str], RunRecord | None],
        store: WorkflowStore,
        registry: Registry,
        sync: Callable[[str | None], None],
        bridge: RunBridge,
        refresh_schedule_status: Callable[[], None] = lambda: None,
    ) -> None:
        super().__init__(application=application, title="Bazzite Scheduler")
        self.set_name("main-window")
        self.prefs = prefs
        self.store = store
        self.registry = registry
        self._sync = sync
        self._refresh_schedule_status = refresh_schedule_status
        self._schedule_rows: dict[str, WorkflowStatus] = {}
        self._desktop_problems: tuple[SyncProblem, ...] = ()
        self.bridge = bridge
        self.editor: EditorPage | None = None
        self.closing = False
        self._active = active
        self._latest = latest
        self.last_toast: Adw.Toast | None = None
        # Per workflow id for as long as the app runs: collapsed cards and the selected card (FR-038); the run state lives in the bridge.
        self.sessions: dict[str, tuple[set[str], str | None]] = {}
        self.set_size_request(600, 480)
        # The editor page is created later, so the breakpoints tell the open editor through their signals instead of holding setters on its widgets (R3).
        self.narrow_breakpoint = self._breakpoint("max-width: 860sp", "narrow")
        self.short_breakpoint = self._breakpoint("max-height: 560sp", "short")
        self.connect("notify::narrow", lambda *_: self._size_state_changed())
        self.connect("notify::short", lambda *_: self._size_state_changed())
        self.set_default_size(prefs.window_width, prefs.window_height)
        if prefs.window_maximized:
            self.maximize()
        load_css()
        self.toasts = Adw.ToastOverlay()
        self.toasts.set_name("toasts")
        self.navigation = Adw.NavigationView()
        self.navigation.set_name("navigation")
        self.start_page = StartPage(
            list_workflows,
            active,
            latest,
            RowCallbacks(
                self.open_workflow,
                self.rename_workflow,
                self.export_workflow,
                self.confirm_delete,
                self.edit_schedule,
                self.toggle_schedule,
                self.bridge.stop_elsewhere,
            ),
        )
        self.navigation.add(self.start_page)
        self.toasts.set_child(self.navigation)
        self.set_content(self.toasts)
        self.connect("close-request", self._on_close)
        # A change of focus ends a run of merged typing, so the next edit is a new undo step (FR-063).
        self.connect(
            "notify::focus-widget",
            lambda *_: self.editor.end_merge() if self.editor else None,
        )
        self.navigation.connect("popped", self._popped)
        self.navigation.connect("notify::visible-page", lambda *_: self._sync_actions())
        self.back_action = Gio.SimpleAction.new("back", None)
        self.back_action.connect("activate", lambda *_: self.go_back())
        self.add_action(self.back_action)
        self.library_action = Gio.SimpleAction.new("toggle-library", None)
        self.library_action.connect(
            "activate", lambda *_: self.editor and self.editor.toggle_library()
        )
        self.add_action(self.library_action)
        self.run_action = self._add("run", lambda e: e.run())
        self.step_action = self._add("step", lambda e: e.step())
        self.stop_action = self._add("stop", lambda e: e.stop())
        self.copy_log_action = self._add("copy-log", lambda e: e.copy_log())
        self.undo_action = self._add("undo", lambda e: e.undo())
        self.redo_action = self._add("redo", lambda e: e.redo())
        self.review_action = self._add("review", lambda e: e.review())
        self.bottom_action = self._add(
            "toggle-bottom-pane", lambda e: e.toggle_bottom_pane()
        )
        self.search_action = Gio.SimpleAction.new("search-library", None)
        self.search_action.connect("activate", lambda *_: self._search())
        self.add_action(self.search_action)
        self.change_type_action = Gio.SimpleAction.new("change-type", None)
        self.change_type_action.connect("activate", lambda *_: self.show_change_type())
        self.add_action(self.change_type_action)
        self.export_action = Gio.SimpleAction.new("export", None)
        self.export_action.connect(
            "activate",
            lambda *_: (
                self.editor and self.export_workflow(self.editor.document.workflow.id)
            ),
        )
        self.add_action(self.export_action)
        # Rows show Running and the last result from other processes too, so the start view is refreshed every 2 s while the window is visible (R8, T102).
        self.poller = Poller(self._poll)
        self.connect("map", lambda *_: self.poller.start())
        self.connect("unmap", lambda *_: self.poller.stop())
        self.connect("destroy", lambda *_: self.poller.stop())
        self._sync_actions()

    def _breakpoint(self, condition: str, name: str) -> Adw.Breakpoint:
        breakpoint_ = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(condition))
        breakpoint_.add_setter(self, name, True)
        self.add_breakpoint(breakpoint_)
        return breakpoint_

    def _size_state_changed(self) -> None:
        if self.editor is not None:
            self._apply_size_state(self.editor)

    def _apply_size_state(self, editor: EditorPage) -> None:
        editor.set_narrow(self.narrow)
        editor.set_short(self.short)

    def _poll(self) -> None:
        editor = self.editor
        if editor is None:
            self.start_page.refresh()
        else:
            self._poll_external_run(editor)
            editor.autosave.check_disk()
            if editor.bottom_stack.get_visible_child_name() == "history":
                editor.history_pane.refresh()
        self._refresh_schedule_status()

    def set_schedule_status(
        self, rows: list[WorkflowStatus], needs_repair: bool
    ) -> None:
        self._schedule_rows = {row.workflow_id: row for row in rows}
        self.start_page.set_schedule_status(rows, needs_repair)
        self._update_schedule_header()

    def set_desktop_problems(self, problems: Sequence[SyncProblem]) -> None:
        self._desktop_problems = tuple(problems)
        self._update_schedule_header()

    def _update_schedule_header(self) -> None:
        editor = self.editor
        if editor is None:
            return
        status = self._schedule_rows.get(editor.document.workflow.id)
        if (scheduled := editor.canvas.schedule_header()) is not None:
            scheduled.set_status(status)
        if (event := editor.canvas.event_header()) is not None:
            event.set_status(status)
        if (folder := editor.canvas.folder_header()) is not None:
            folder.set_status(status)
        if (desktop := editor.canvas.desktop_header()) is not None:
            desktop.set_problems(self._desktop_problems)

    def edit_schedule(self, workflow_id: str) -> None:
        self.open_workflow(workflow_id)
        editor = self.editor
        if (
            editor is not None
            and editor.document.workflow.id == workflow_id
            and (header := editor.canvas.schedule_header()) is not None
        ):
            editor.canvas.get_vadjustment().set_value(0)
            header.expand()

    def toggle_schedule(self, workflow_id: str, enabled: bool) -> None:
        try:
            workflow = self.store.load(workflow_id)
            if (
                workflow.type is not WorkflowType.SCHEDULED
                or workflow.trust is Trust.UNTRUSTED
            ):
                return
            if enabled and workflow.trigger.schedule is None:
                self.edit_schedule(workflow_id)
                return
            self.store.update_fields(workflow_id, enabled=enabled)
        except (WorkflowLoadError, WorkflowNotFound, OSError) as error:
            self.toast(f"The schedule could not be changed: {error}")
            return
        self._sync(workflow_id)
        self.start_page.refresh(True)

    def _poll_external_run(self, editor: EditorPage) -> None:
        """A run of the open workflow started or ended in another process (R8, T191)."""
        session = editor.session
        if session.state is not UiRunState.IDLE and session.origin is RunOrigin.EDITOR:
            return  # this editor's own run holds the lock
        workflow_id = editor.document.workflow.id
        run_id = self._active(workflow_id)
        if run_id is None:
            if (
                session.origin is RunOrigin.ELSEWHERE
                and session.state is not UiRunState.IDLE
            ):
                session.set_elsewhere(None)
            return
        if (
            session.origin is RunOrigin.ELSEWHERE
            and session.state is not UiRunState.IDLE
        ):
            return
        record = self._latest(workflow_id)
        if record is None or record.run_id != run_id:
            return  # the record is written a moment after the lock is taken; the next poll sees it
        session.set_elsewhere(record.trigger)
        self.toast(f"A run started from {run_trigger_label(record)}")

    def _search(self) -> None:
        """Ctrl+F: the library search in the editor, the workflow search on the start view."""
        if self.editor is not None:
            self.editor.open_search()
        else:
            self.start_page.search_bar.set_search_mode(True)
            self.start_page.search_entry.grab_focus()

    def _add(self, name: str, call: Callable[[EditorPage], None]) -> Gio.SimpleAction:
        """A window action that acts on the open editor."""
        action = Gio.SimpleAction.new(name, None)

        def activate(*_args: object) -> None:
            if self.editor is not None:
                call(self.editor)

        action.connect("activate", activate)
        self.add_action(action)
        return action

    def _sync_actions(self) -> None:
        editor = self.editor
        shown = editor is not None
        self.back_action.set_enabled(shown)
        self.library_action.set_enabled(shown)
        self.bottom_action.set_enabled(shown)
        buttons = editor.session.buttons() if editor else None
        self.run_action.set_enabled(bool(buttons and buttons.run))
        self.step_action.set_enabled(bool(buttons and buttons.step))
        self.stop_action.set_enabled(bool(buttons and buttons.stop))
        self.copy_log_action.set_enabled(bool(editor and editor.can_copy_log))
        self.export_action.set_enabled(shown)
        self.change_type_action.set_enabled(
            bool(buttons and buttons.editable and len(TYPES) > 1)
        )
        self.undo_action.set_enabled(bool(editor and editor.can_undo))
        self.redo_action.set_enabled(bool(editor and editor.can_redo))
        self.review_action.set_enabled(bool(editor and editor.untrusted))

    # Editor

    def update_prefs(self, **changes: Any) -> None:
        """Remember window and editor preferences right away."""
        self.prefs = replace(self.prefs, **changes)
        with contextlib.suppress(OSError):
            preferences.save(self.prefs)

    def show_type_picker(self) -> None:
        TypePicker(self.create_workflow).present(self)

    def show_shortcuts(self) -> None:
        """The Keyboard Shortcuts window (FR-066)."""
        dialog = Adw.ShortcutsDialog()
        for title, items in SHORTCUTS:
            section = Adw.ShortcutsSection(title=title)
            for label, accelerator in items:
                section.add(Adw.ShortcutsItem.new(label, accelerator))
            dialog.add(section)
        self.shortcuts_dialog = dialog
        dialog.present(self)

    def show_change_type(self) -> None:
        """Convert To (FR-014): the type picker opens with the current type selected."""
        editor = self.editor
        if editor is None or not self.change_type_action.get_enabled():
            return
        self.type_picker = TypePicker(
            self.change_type,
            types=TYPES,
            title="Change Type",
            create_label="Change",
            current=editor.document.workflow.type,
        )
        self.type_picker.present(self)

    def change_type(self, workflow_type: WorkflowType) -> None:
        """Replace the type, save, and let the trigger sync add the new type's triggers and drop the old ones (trust is untouched)."""
        editor = self.editor
        if editor is None or workflow_type == editor.document.workflow.type:
            return
        if not editor.document.apply(ChangeType(workflow_type)):
            return
        # A save is always followed by a trigger sync (Autosave.flush).
        if editor.autosave.flush():
            self.toast(f"Changed to {type_title(workflow_type)}")
        else:
            self.toast("The type was changed but could not be saved.")

    def create_workflow(self, workflow_type: WorkflowType) -> None:
        """Save an empty trusted workflow and open it with the name field focused (FR-013)."""
        workflow = Workflow(
            id=str(uuid.uuid4()),
            name=UNTITLED,
            type=workflow_type,
            trust=Trust.TRUSTED,
            trigger=trigger_defaults(workflow_type, Trust.TRUSTED),
        )
        try:
            self.store.save(workflow)
        except (OSError, ValueError) as error:
            self.toast(f"The workflow could not be created: {error}")
            return
        self._sync(workflow.id)
        self.start_page.refresh(True)
        self.open_workflow(workflow.id, focus_name=True)

    def open_workflow(self, workflow_id: str, focus_name: bool = False) -> None:
        editor = self.editor
        if editor is not None:
            if editor.document.workflow.id != workflow_id:
                # Another workflow was asked for (New from inside the editor): save and close this one first.
                self.leave_editor(
                    lambda: self._close_then_open(workflow_id, focus_name)
                )
            return
        try:
            workflow = self.store.load(workflow_id)
        except (WorkflowLoadError, WorkflowNotFound) as error:
            self.toast(
                f"This workflow cannot be opened: {getattr(error, 'problem', error)}"
            )
            return
        document = WorkflowDocument(workflow, self.registry)
        collapsed, selected = self.sessions.get(workflow_id, (None, None))
        autosave = Autosave(document, self.store, self._sync)
        self.editor = EditorPage(
            document,
            autosave,
            self.registry,
            self.prefs,
            self.update_prefs,
            lambda: [
                (s.id, s.workflow.name)
                for s in self.store.list()
                if s.workflow is not None
            ],
            self.bridge,
            lambda: self.store.runs.list(workflow_id),
            collapsed,
            selected,
        )
        self.editor.run_state_changed = self._sync_actions
        self._apply_size_state(self.editor)
        self.navigation.push(self.editor)
        self._update_schedule_header()
        self._poll_external_run(self.editor)
        self._sync_actions()
        if focus_name:
            self.editor.focus_name()

    # Start view: rename, export, import, delete

    def rename_workflow(self, workflow_id: str, name: str) -> None:
        """Rename in place from the start view; the file is saved and the triggers resynced (FR-006)."""
        try:
            workflow = self.store.load(workflow_id)
            self.store.save(RenameWorkflow(name).apply(workflow, self.registry))
        except (WorkflowLoadError, WorkflowNotFound, OSError, ValueError) as error:
            self.toast(f"The workflow could not be renamed: {error}")
        else:
            self._sync(workflow_id)
        self.start_page.refresh(True)

    def export_workflow(self, workflow_id: str) -> None:
        """Ask where to save, then write the file (FR-008)."""
        open_here = (
            self.editor is not None and self.editor.document.workflow.id == workflow_id
        )
        if open_here and not self.editor.autosave.flush():  # type: ignore[union-attr]
            self.toast("The workflow could not be saved, so it was not exported.")
            return
        name = next(
            (
                s.workflow.name
                for s in self.store.list()
                if s.id == workflow_id and s.workflow is not None
            ),
            workflow_id,
        )
        dialog = Gtk.FileDialog(title="Export Workflow", initial_name=f"{name}.json")

        def chosen(source: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                file = source.save_finish(result)
            except GLib.Error:
                return  # cancelled
            self.write_export(workflow_id, file)

        dialog.save(self, None, chosen)

    def write_export(self, workflow_id: str, file: Gio.File) -> None:
        """Write the export bytes (the raw file for one that cannot be opened) without blocking the window (R17)."""
        done_text = "Workflow exported"
        raw = False
        try:
            try:
                data = self.store.export_bytes(workflow_id, self.registry)
            except WorkflowLoadError:
                data = self.store.raw_bytes(workflow_id)
                done_text = RAW_EXPORT_TEXT
                raw = True
        except (WorkflowNotFound, OSError) as error:
            self.toast(f"The workflow could not be exported: {error}")
            return

        # The raw file may still hold secret values, so only its owner may read the copy.
        self.write_bytes(file, data, done_text, private=raw)

    def write_bytes(
        self,
        file: Gio.File,
        data: bytes,
        done_text: str = "Workflow exported",
        private: bool = False,
    ) -> None:
        def done(source: Gio.File, result: Gio.AsyncResult) -> None:
            try:
                source.replace_contents_finish(result)
            except GLib.Error as error:
                self.toast(f"The workflow could not be exported: {error.message}")
            else:
                self.toast(done_text)

        flags = Gio.FileCreateFlags.REPLACE_DESTINATION
        if private:
            flags |= Gio.FileCreateFlags.PRIVATE
        file.replace_contents_async(data, None, False, flags, None, done)

    def import_data(self, data: bytes) -> None:
        """Store an untrusted copy and open it; nothing runs and no trigger turns on (FR-009)."""
        try:
            workflow = self.store.import_bytes(data)
        except WorkflowLoadError, ValueError, KeyError, TypeError:
            self.toast("The file is not a valid workflow")
            return
        self.start_page.refresh(True)
        if self.editor is None:
            self.open_workflow(workflow.id)
        else:
            self.toast(f"Imported {workflow.name}. Find it on the Workflows page.")

    def choose_import(self) -> None:
        dialog = Gtk.FileDialog(title="Import Workflow")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        json_filter = Gtk.FileFilter(name="Workflow files")
        json_filter.add_pattern("*.json")
        filters.append(json_filter)
        dialog.set_filters(filters)

        def chosen(source: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                file = source.open_finish(result)
            except GLib.Error:
                return  # cancelled
            file.load_contents_async(None, loaded)

        def loaded(file: Gio.File, result: Gio.AsyncResult) -> None:
            try:
                _ok, data, _etag = file.load_contents_finish(result)
            except GLib.Error as error:
                self.toast(f"The file could not be read: {error.message}")
                return
            self.import_data(bytes(data))

        dialog.open(self, None, chosen)

    def confirm_delete(self, workflow_id: str) -> None:
        name = next(
            (
                s.workflow.name
                for s in self.store.list()
                if s.id == workflow_id and s.workflow is not None
            ),
            workflow_id,
        )
        dialog = Adw.AlertDialog(
            heading=f"Delete \u201c{name}\u201d?",
            body="Its schedule and run history are removed too. This cannot be undone.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def responded(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "delete":
                self.delete_workflow(workflow_id)

        dialog.connect("response", responded)
        self.delete_dialog = dialog
        dialog.present(self)

    def delete_workflow(self, workflow_id: str) -> None:
        """Stop an active run before deleting its files and trigger units."""
        if self._active(workflow_id):
            try:
                workflow = self.store.load(workflow_id)
                if workflow.type is WorkflowType.SCHEDULED and workflow.trigger.enabled:
                    self.store.update_fields(workflow_id, enabled=False)
                    self._sync(workflow_id)
            except WorkflowLoadError:
                pass
            except (WorkflowNotFound, OSError) as error:
                self.toast(f"The workflow could not be deleted: {error}")
                return

            def stopped(result: StopResult) -> None:
                if result is StopResult.STILL_RUNNING:
                    self.toast(
                        "The workflow could not be stopped. Try deleting it again after it ends."
                    )
                else:
                    self._delete_stopped_workflow(workflow_id)

            self.bridge.stop_elsewhere(workflow_id, stopped)
            return
        self._delete_stopped_workflow(workflow_id)

    def _delete_stopped_workflow(self, workflow_id: str) -> None:
        try:
            self.store.delete(workflow_id)
        except (WorkflowNotFound, OSError) as error:
            self.toast(f"The workflow could not be deleted: {error}")
        else:
            self.bridge.sessions.pop(workflow_id, None)
            self.sessions.pop(workflow_id, None)
            self._sync(workflow_id)
            self.toast("Workflow deleted")
        self.start_page.refresh(True)

    def _close_then_open(self, workflow_id: str, focus_name: bool) -> None:
        self.navigation.pop()
        if self.editor is not None:
            # The popped signal can come after the transition; close the page now.
            self._popped(self.navigation, self.navigation.get_visible_page())
        self.open_workflow(workflow_id, focus_name)

    def go_back(self) -> None:
        if self.editor is not None:
            self.leave_editor(lambda: self.navigation.pop())

    def leave_editor(self, proceed: Callable[[], None]) -> None:
        """Run `proceed` once the open workflow is saved; when saving fails, ask what to do (FR-062)."""
        editor = self.editor
        if editor is None or editor.autosave.flush():
            proceed()
        else:
            self.show_save_failed(proceed)

    def show_save_failed(self, proceed: Callable[[], None]) -> None:
        """The "Save failed" dialog: Try Again saves once more, Export writes the unsaved copy, Cancel stays."""
        editor = self.editor
        if editor is None:
            return
        dialog = Adw.AlertDialog(
            heading="Save failed",
            body=f"{editor.document.save_error or 'The workflow could not be saved.'} Your changes are still open in this window.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("export", "Export")
        dialog.add_response("retry", "Try Again")
        dialog.set_response_appearance("retry", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("retry")
        dialog.set_close_response("cancel")

        def responded(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "retry":
                self.leave_editor(proceed)
            elif response == "export":
                self.export_unsaved()

        dialog.connect("response", responded)
        self.save_failed_dialog = dialog
        dialog.present(self)

    def export_unsaved(self) -> None:
        """Export what the editor holds, for when the file cannot be written."""
        editor = self.editor
        if editor is None:
            return
        workflow = editor.document.workflow
        data = self.store.export_workflow(workflow, self.registry)
        dialog = Gtk.FileDialog(
            title="Export Workflow", initial_name=f"{workflow.name}.json"
        )

        def chosen(source: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                file = source.save_finish(result)
            except GLib.Error:
                return  # cancelled
            self.write_bytes(file, data)

        dialog.save(self, None, chosen)

    def _popped(
        self, _navigation: Adw.NavigationView, _page: Adw.NavigationPage
    ) -> None:
        if self.editor is not None:
            editor = self.editor
            editor.close()
            self.sessions[editor.document.workflow.id] = (
                editor.model.collapsed,
                editor.model.selected,
            )
            self.editor = None
        self.start_page.refresh(True)
        self._sync_actions()

    def toast(self, text: str) -> None:
        self.last_toast = Adw.Toast(title=text, use_markup=False)
        self.toasts.add_toast(self.last_toast)
        self.announce(text)

    def toast_with_undo(self, text: str) -> None:
        """A toast whose Undo button runs `win.undo` (FR-039)."""
        self.last_toast = Adw.Toast(
            title=text,
            use_markup=False,
            button_label="Undo",
            action_name="win.undo",
        )
        self.toasts.add_toast(self.last_toast)
        self.announce(text)

    def toast_run_refused(self, workflow_id: str) -> None:
        """ "This workflow is already running" with a Stop button for the other run (004 FR-019)."""
        text = "This workflow is already running"
        self.last_toast = Adw.Toast(
            title=text,
            use_markup=False,
            button_label="Stop",
            action_name="app.stop-run",
            action_target=GLib.Variant("s", workflow_id),
        )
        self.toasts.add_toast(self.last_toast)
        self.announce(text)

    def announce(self, text: str) -> None:
        """Tell screen readers `text` (FR-068); never pass secrets."""
        # Without an accessibility bus GTK falls back to its test context, where announce() is a null function and crashes the app.
        context = self.get_at_context()
        if context is None or context.__gtype__.name == "GtkTestATContext":
            return
        Gtk.Accessible.announce(self, text, Gtk.AccessibleAnnouncementPriority.MEDIUM)

    def _on_close(self, _window: Adw.ApplicationWindow) -> bool:
        """Save first (FR-062), then ask before closing over an editor run (R7); True keeps the window open."""
        if self.closing:
            return False
        if self.editor is not None and not self.editor.autosave.flush():
            self.show_save_failed(self.close_now)
            return True
        if self.bridge.has_active():
            self.show_stop_and_close()
            return True
        self._remember_size()
        return False

    def close_now(self) -> None:
        """Close once the save problem is settled, still asking about a run."""
        self.close()

    def show_stop_and_close(self) -> None:
        dialog = Adw.AlertDialog(
            heading="Stop the run and close?",
            body="A workflow is running. Closing the window stops it.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("stop", "Stop and Close")
        dialog.set_response_appearance("stop", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def responded(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "stop":
                self.stop_and_close()

        dialog.connect("response", responded)
        self.stop_close_dialog = dialog
        dialog.present(self)

    def stop_and_close(self) -> None:
        """Stop every editor run, hide the window, and keep the app alive until the run threads end (R7)."""
        self._remember_size()
        self.closing = True
        application = self.get_application()
        if application is not None:
            application.hold()
        self.set_visible(False)
        self.bridge.stop_all()
        self.finish_close_if_idle()

    def finish_close_if_idle(self) -> None:
        """Called after every ended run: when the last one is over, close for good and let the app go."""
        if not self.closing or self.bridge.has_active():
            return
        self.closing = False
        application = self.get_application()
        if self.editor is not None:
            self.editor.close()
            self.editor = None
        self.destroy()
        if application is not None:
            application.release()

    def _remember_size(self) -> None:
        width, height = self.get_default_size()
        maximized = self.is_maximized()
        # A maximized window keeps the last unmaximized size.
        updated = replace(
            self.prefs,
            window_maximized=maximized,
            **(
                {}
                if maximized or width <= 0 or height <= 0
                else {"window_width": width, "window_height": height}
            ),
        )
        self.prefs = updated
        with contextlib.suppress(OSError):
            preferences.save(updated)
