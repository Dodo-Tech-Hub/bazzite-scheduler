"""The application: single instance (research R16), stores, startup trigger sync, and `main()`."""

import sys
from collections.abc import Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio  # noqa: E402

from bazzite_scheduler.actions import load_registry  # noqa: E402
from bazzite_scheduler.engine.model import Workflow  # noqa: E402
from bazzite_scheduler.storage import preferences  # noqa: E402
from bazzite_scheduler.storage.runs import RunRecordStore  # noqa: E402
from bazzite_scheduler.storage.workflows import StoredWorkflow, WorkflowStore  # noqa: E402
from bazzite_scheduler.ui.run_bridge import TriggerSyncer  # noqa: E402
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
        self.window: MainWindow | None = None
        self.connect("startup", self._on_startup)
        new = Gio.SimpleAction.new("new", None)
        new.connect("activate", lambda *_: self.new_workflow())
        self.add_action(new)
        self.set_accels_for_action("app.new", ["<Control>n"])
        self.set_accels_for_action("win.back", ["<Alt>Left"])
        self.set_accels_for_action("win.toggle-library", ["F9"])

    def _all_workflows(self) -> list[Workflow]:
        return [s.workflow for s in self.store.list() if s.workflow is not None]

    def list_workflows(self) -> list[StoredWorkflow]:
        return self.store.list()

    def _on_startup(self, _app: Adw.Application) -> None:
        # Reconcile units with the stored workflows once per start, silently (001 research R26).
        self.syncer.sync_triggers(None)

    def new_workflow(self) -> None:
        """Ctrl+N: ask for the type, then create and open the workflow (FR-011, FR-013)."""
        self.activate()
        if self.window is not None:
            self.window.show_type_picker()

    def do_activate(self) -> None:
        if self.window is None:
            self.window = MainWindow(
                self,
                self.preferences,
                self.list_workflows,
                lambda workflow_id: (
                    None
                ),  # ponytail: polling of active runs arrives with the start view tasks.
                self.runs.latest,
                self.store,
                self.registry,
                self.syncer.sync_triggers,
            )
        self.window.present()


def main(argv: Sequence[str] = ()) -> int:
    return int(Application().run(["bazzite-scheduler", *argv]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
