"""The application: single instance (research R16), stores, startup trigger sync, and `main()`."""

import sys
from collections.abc import Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib  # noqa: E402

from bazzite_scheduler.actions import load_registry  # noqa: E402
from bazzite_scheduler.engine.launch import RunOutcome, active_run  # noqa: E402
from bazzite_scheduler.engine.model import Workflow  # noqa: E402
from bazzite_scheduler.storage import preferences  # noqa: E402
from bazzite_scheduler.storage.runs import RunRecordStore  # noqa: E402
from bazzite_scheduler.storage.workflows import StoredWorkflow, WorkflowStore  # noqa: E402
from bazzite_scheduler.ui import notifications  # noqa: E402
from bazzite_scheduler.ui.model.run_session import RunSession  # noqa: E402
from bazzite_scheduler.ui.run_bridge import RunBridge, TriggerSyncer  # noqa: E402
from bazzite_scheduler.ui.window import MainWindow  # noqa: E402

APP_ID = "io.github.dodotechhub.bazzitescheduler"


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
        )
        self.window: MainWindow | None = None
        self.connect("startup", self._on_startup)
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
        self.set_accels_for_action("win.back", ["<Alt>Left"])
        self.set_accels_for_action("win.run", ["<Control>r"])
        self.set_accels_for_action("win.step", ["<Control><Shift>r"])
        self.set_accels_for_action("win.stop", ["<Control>period"])
        self.set_accels_for_action("win.undo", ["<Control>z"])
        self.set_accels_for_action("win.redo", ["<Control><Shift>z"])
        self.set_accels_for_action("win.toggle-bottom-pane", ["<Control>j"])
        self.set_accels_for_action("win.toggle-library", ["F9"])
        self.set_accels_for_action("win.search-library", ["<Control>f"])

    def _all_workflows(self) -> list[Workflow]:
        return [s.workflow for s in self.store.list() if s.workflow is not None]

    def list_workflows(self) -> list[StoredWorkflow]:
        return self.store.list()

    def _on_startup(self, _app: Adw.Application) -> None:
        # Reconcile units with the stored workflows once per start, silently (001 research R26).
        self.syncer.sync_triggers(None)

    def _run_finished(
        self, workflow_id: str, session: RunSession, outcome: RunOutcome | None
    ) -> None:
        """An editor run ended: announce it, and send a notification when the window is not focused (FR-054)."""
        text = session.status_line().text
        window = self.window
        if window is not None:
            window.announce(text)
            if window.is_active():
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
        # ponytail: opens the workflow only (the target is "<workflow id>/<run id>"), also selecting the run in the log comes with the notification action tasks.
        self.activate()
        window = self.window
        if window is not None and window.editor is None:
            window.open_workflow(target.get_string().split("/")[0])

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
        self.window.present()


def main(argv: Sequence[str] = ()) -> int:
    return int(Application().run(["bazzite-scheduler", *argv]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
