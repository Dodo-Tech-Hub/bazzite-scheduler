"""Hand-offs between the window and the engine: the trigger sync worker (research R12, 001 research R20).

`sync_triggers` runs `triggers.sync_all` on one serialized background thread, because it calls `systemctl` through the host bridge.
"""

import contextlib
import queue
import threading
from collections.abc import Callable

from bazzite_scheduler import triggers
from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.triggers import SyncProblem

ProblemsCallback = Callable[[list[SyncProblem]], None]


class TriggerSyncer:
    """One daemon worker; requests run in order. `on_problems` is called on the worker thread, so hop to the main loop inside it."""

    def __init__(
        self,
        load_all: Callable[[], list[Workflow]],
        on_problems: ProblemsCallback | None = None,
    ) -> None:
        self._load_all = load_all
        self._on_problems = on_problems
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def sync_triggers(self, only: str | None = None) -> None:
        """Reconcile every trigger family with all stored workflows; `only` limits the work to one workflow id."""
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
        self._queue.put(only)

    def wait(self) -> None:
        """Block until every request so far is done (tests, and before the app quits)."""
        self._queue.join()

    def _work(self) -> None:
        while True:
            only = self._queue.get()
            try:
                # ponytail: a failed sync is dropped silently, show a toast once 004 makes syncing visible.
                with contextlib.suppress(Exception):
                    problems = triggers.sync_all(self._load_all(), only)
                    if self._on_problems is not None:
                        self._on_problems(problems)
            finally:
                self._queue.task_done()
