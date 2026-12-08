"""The application: single instance (research R16), stores, startup trigger sync, and `main()`."""

import sys
from collections.abc import Sequence
from importlib import metadata

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from bazzite_scheduler.actions import load_registry  # noqa: E402
from bazzite_scheduler.engine.launch import RunOutcome, StopResult, active_run  # noqa: E402
from bazzite_scheduler.engine.model import Workflow, is_uuid  # noqa: E402
from bazzite_scheduler.storage import preferences  # noqa: E402
from bazzite_scheduler.storage.runs import RunRecordStore  # noqa: E402
from bazzite_scheduler.storage.workflows import StoredWorkflow, WorkflowStore  # noqa: E402
from bazzite_scheduler.ui import notifications  # noqa: E402
from bazzite_scheduler.ui.model.run_session import (  # noqa: E402
    RunOrigin,
    RunSession,
    UiRunState,
)
from bazzite_scheduler.ui.run_bridge import RunBridge, TriggerSyncer  # noqa: E402
from bazzite_scheduler.ui.window import MainWindow  # noqa: E402

APP_ID = "io.github.dodotechhub.bazzitescheduler"
SHUTDOWN_SYNC_SECONDS = 10.0


class Application(Adw.Application):
    def __init__(
        self,
        application_id: str = APP_ID,
        flags: Gio.ApplicationFlags = Gio.ApplicationFlags.DEFAULT_FLAGS,
    ) -> None:
        super().__init__(application_id=application_id, flags=flags)
        self.registry = load_registry()
        self.runs = RunRecordStore()
        self.store = WorkflowStore(runs=self.runs)
        self.preferences = preferences.load()
        self.syncer = TriggerSyncer(self._all_workflows)
        self.bridge = RunBridge(
            self.registry,
            self.store,
            self.runs,
            finished=self._run_finished,
            sync=self.syncer.sync_triggers,
            refused=self._run_refused,
        )
        self._window: MainWindow | None = None
        self.about_dialog: Adw.AboutDialog | None = None
        self.connect("startup", self._on_startup)
        self.connect("shutdown", self._on_shutdown)
        new = Gio.SimpleAction.new("new", None)
        new.connect("activate", lambda *_: self.new_workflow())
        self.add_action(new)
        self.set_accels_for_action("app.new", ["<Control>n"])
        import_action = Gio.SimpleAction.new("import", None)
        import_action.connect("activate", lambda *_: self.import_workflow())
        self.add_action(import_action)
        self.set_accels_for_action("app.import", ["<Control>o"])
        shortcuts = Gio.SimpleAction.new("shortcuts", None)
        shortcuts.connect("activate", lambda *_: self.show_shortcuts())
        self.add_action(shortcuts)
        self.set_accels_for_action("app.shortcuts", ["<Control>question"])
        show_run = Gio.SimpleAction.new("show-run", GLib.VariantType.new("s"))
        show_run.connect("activate", self._show_run)
        self.add_action(show_run)
        stop_run_action = Gio.SimpleAction.new("stop-run", GLib.VariantType.new("s"))
        stop_run_action.connect(
            "activate", lambda _a, target: self.stop_run(target.get_string())
        )
        self.add_action(stop_run_action)
        about = Gio.SimpleAction.new("about", None)
        about.connect("activate", lambda *_: self.show_about())
        self.add_action(about)
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit_app())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Control>q"])
        self.set_accels_for_action("win.back", ["<Alt>Left"])
        self.set_accels_for_action("win.run", ["<Control>r"])
        self.set_accels_for_action("win.step", ["<Control><Shift>r"])
        self.set_accels_for_action("win.stop", ["<Control>period"])
        self.set_accels_for_action("win.undo", ["<Control>z"])
        self.set_accels_for_action("win.redo", ["<Control><Shift>z"])
        self.set_accels_for_action("win.toggle-bottom-pane", ["<Control>j"])
        self.set_accels_for_action("win.toggle-library", ["F9"])
        self.set_accels_for_action("win.search-library", ["<Control>f"])

    @property
    def window(self) -> MainWindow | None:
        """The main window; None once it was destroyed (a destroyed window has no application)."""
        window = self._window
        if window is not None and window.get_application() is None:
            self._window = None
        return self._window

    @window.setter
    def window(self, window: MainWindow | None) -> None:
        self._window = window

    def _all_workflows(self) -> list[Workflow]:
        return [s.workflow for s in self.store.list() if s.workflow is not None]

    def list_workflows(self) -> list[StoredWorkflow]:
        return self.store.list()

    def _on_startup(self, _app: Adw.Application) -> None:
        # Reconcile units with the stored workflows once per start, silently (001 research R26).
        self.syncer.sync_triggers(None)

    def _on_shutdown(self, _app: Adw.Application) -> None:
        # The last save may have queued a trigger sync; let it finish so the units match the file (bounded, so a stuck systemctl cannot hold the quit).
        self.syncer.wait(SHUTDOWN_SYNC_SECONDS)

    def _run_finished(
        self, workflow_id: str, session: RunSession, outcome: RunOutcome | None
    ) -> None:
        """An editor run ended: announce it, and send a notification when the window is not focused (FR-054)."""
        text = session.status_line().text
        window = self.window
        notifications.withdraw(self, f"running-{workflow_id}")
        if window is not None:
            window.finish_close_if_idle()
            if window.closing:
                return
            window.announce(text)
            if window.is_active() and window.get_visible():
                return
        record = outcome.record if outcome else None
        name = record.workflow_name if record else "Workflow"
        result = session.result.value if session.result else "failed"
        notifications.send(
            notifications.run_ended(
                workflow_id, name, record.run_id if record else None, result, text
            ),
            self,
        )

    def _show_run(self, _action: Gio.SimpleAction, target: GLib.Variant) -> None:
        """`<workflow id>/<run id>`: open the workflow and pick that run in its log (R22)."""
        workflow_id, _, run_id = target.get_string().partition("/")
        self.activate()
        window = self.window
        if window is None:
            return
        editor = window.editor
        if editor is not None and editor.document.workflow.id != workflow_id:
            window.go_back()
            editor = window.editor
        if editor is None:
            window.open_workflow(workflow_id)
            editor = window.editor
        if editor is not None and run_id:
            editor.show_run(run_id)

    def stop_run(self, workflow_id: str) -> None:
        """`app.stop-run`: stop the run of this workflow in any process. Started only for this action there is no window: the app is held while the worker waits and quits afterwards (R22)."""
        if not is_uuid(workflow_id):
            return  # the D-Bus argument is untrusted: it names files in the runtime folder
        session = self.bridge.sessions.get(workflow_id)
        if (
            session is not None
            and session.origin is RunOrigin.EDITOR
            and session.state is not UiRunState.IDLE
        ):
            self.bridge.stop(workflow_id)
            return
        self.hold()
        self.bridge.stop_elsewhere(workflow_id, self._stop_done)

    def _stop_done(self, _result: StopResult) -> None:
        self.release()

    def _run_refused(self, workflow_id: str) -> None:
        if self.window is not None:
            self.window.toast_run_refused(workflow_id)

    def _window_active_changed(self, window: MainWindow) -> None:
        """While no window has the focus, a running editor run keeps a notification with a Stop button (R22)."""
        for workflow_id in list(self.bridge.sessions):
            session = self.bridge.sessions[workflow_id]
            if (
                session.state is UiRunState.IDLE
                or session.origin is not RunOrigin.EDITOR
            ):
                continue
            key = f"running-{workflow_id}"
            if window.is_active():
                notifications.withdraw(self, key)
            else:
                name = next(
                    (
                        s.workflow.name
                        for s in self.store.list()
                        if s.id == workflow_id and s.workflow is not None
                    ),
                    "Workflow",
                )
                notifications.send(
                    notifications.running(workflow_id, name, session.run_id), self
                )

    def quit_app(self) -> None:
        """Ctrl+Q: close the window, which asks first when a run is active."""
        if self.window is not None:
            self.window.close()
        else:
            self.quit()

    def show_about(self) -> None:
        self.activate()
        if self.window is None:
            return
        try:
            version = metadata.version("bazzite-scheduler")
        except metadata.PackageNotFoundError:
            version = ""
        dialog = Adw.AboutDialog(
            application_name="Bazzite Scheduler",
            application_icon=APP_ID,
            developer_name="Dodo Tech Hub",
            version=version,
            website="https://github.com/Dodo-Tech-Hub/bazzite-scheduler",
            license_type=Gtk.License.APACHE_2_0,
        )
        self.about_dialog = dialog
        dialog.present(self.window)

    def new_workflow(self) -> None:
        """Ctrl+N: ask for the type, then create and open the workflow (FR-011, FR-013)."""
        self.activate()
        if self.window is not None:
            self.window.show_type_picker()

    def show_shortcuts(self) -> None:
        """Ctrl+?: list every shortcut (FR-066)."""
        self.activate()
        if self.window is not None:
            self.window.show_shortcuts()

    def import_workflow(self) -> None:
        """Ctrl+O: choose a file and import it as an untrusted copy (FR-009)."""
        self.activate()
        if self.window is not None:
            self.window.choose_import()

    def do_activate(self) -> None:
        if self.window is None:
            self.window = MainWindow(
                self,
                self.preferences,
                self.list_workflows,
                active_run,
                self.runs.latest,
                self.store,
                self.registry,
                self.syncer.sync_triggers,
                self.bridge,
            )
            self.window.connect(
                "notify::is-active", lambda w, _p: self._window_active_changed(w)
            )
        self.window.present()


def main(argv: Sequence[str] = ()) -> int:
    return int(Application().run(["bazzite-scheduler", *argv]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
