"""Hand-offs between the window and the engine: editor runs on a worker thread (research R7) and the trigger sync worker (research R12, 001 research R20).

`sync_triggers` runs `triggers.sync_all` on one serialized background thread, because it calls `systemctl` through the host bridge.
"""

import contextlib
import queue
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import replace

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402

from bazzite_scheduler import triggers  # noqa: E402
from bazzite_scheduler.engine import events  # noqa: E402
from bazzite_scheduler.engine.launch import (  # noqa: E402
    RunOutcome,
    StopResult,
    start_run,
)
from bazzite_scheduler.engine.model import (  # noqa: E402
    Reason,
    RunResult,
    SettingValue,
    Trigger,
    Trust,
    Workflow,
)
from bazzite_scheduler.engine.questions import DialogAnswerer  # noqa: E402
from bazzite_scheduler.engine.registry import Registry  # noqa: E402
from bazzite_scheduler.engine.runner import (  # noqa: E402
    HIDDEN,
    RunControl,
    ShowAnswer,
)
from bazzite_scheduler.storage.runs import RunRecordStore  # noqa: E402
from bazzite_scheduler.storage.workflows import (  # noqa: E402
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.triggers import SyncProblem  # noqa: E402
from bazzite_scheduler.triggers.schedule_run import stop_with_schedule_fallback  # noqa: E402
from bazzite_scheduler.ui.model.run_session import (  # noqa: E402
    RunSession,
    UiRunState,
)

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
        self._queue: queue.Queue[Callable[[], None]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def sync_triggers(self, only: str | None = None) -> None:
        """Reconcile every trigger family with all stored workflows; `only` limits the work to one workflow id."""

        def sync() -> None:
            problems = triggers.sync_all(self._load_all(), only)
            if self._on_problems is not None:
                self._on_problems(problems)

        self.submit(sync)

    def submit(self, work: Callable[[], None]) -> None:
        """Serialize work that reads or changes the same units."""
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
        self._queue.put(work)

    def wait(self, timeout: float | None = None) -> bool:
        """Block until every request so far is done (tests, and before the app quits); False when `timeout` seconds passed first."""
        if timeout is None:
            self._queue.join()
            return True
        deadline = time.monotonic() + timeout
        while self._queue.unfinished_tasks:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)
        return True

    def _work(self) -> None:
        while True:
            work = self._queue.get()
            try:
                with contextlib.suppress(Exception):
                    work()
            finally:
                self._queue.task_done()


Post = Callable[[Callable[[], None]], None]
FinishedCallback = Callable[[str, RunSession, RunOutcome | None], None]


def post_to_main_loop(call: Callable[[], None]) -> None:
    """Run `call` on the GLib main loop (the default `post`)."""

    def once() -> bool:
        call()
        return False

    GLib.idle_add(once)


class RunBridge:
    """Editor runs: one `RunSession` per workflow id, a fresh `RunControl` per run, and the worker thread in between.

    Events and the final outcome reach the sessions through `post`, which must run its argument on the main thread.
    """

    def __init__(
        self,
        registry: Registry,
        store: WorkflowStore,
        runs: RunRecordStore,
        finished: FinishedCallback | None = None,
        post: Post = post_to_main_loop,
        run: Callable[..., RunOutcome] = start_run,
        sync: Callable[[str | None], None] = lambda _id: None,
        refused: Callable[[str], None] = lambda _id: None,
        stop: Callable[[str], StopResult] = stop_with_schedule_fallback,
    ) -> None:
        self.registry = registry
        self.store = store
        self.runs = runs
        self._finished = finished
        self._post = post
        self._run = run
        self._sync = sync
        self._refused = refused
        self._stop = stop
        self.sessions: dict[str, RunSession] = {}
        self._controls: dict[str, RunControl] = {}

    def session(self, workflow_id: str) -> RunSession:
        """The one session of this workflow, kept so going back and reopening shows the same run (FR-038)."""
        if workflow_id not in self.sessions:
            self.sessions[workflow_id] = RunSession()
        return self.sessions[workflow_id]

    def needs_review(self, workflow_id: str) -> bool:
        """True when the stored workflow is not trusted; a file that cannot be read is left to the run to report."""
        try:
            return self.store.load(workflow_id).trust is Trust.UNTRUSTED
        except WorkflowLoadError, WorkflowNotFound:
            return False

    def trust(self, workflow_id: str, reviewed: Workflow) -> Workflow:
        """Mark the stored workflow trusted after a confirmed review, then resync its triggers (FR-059).

        Only the explicit Trust button of the review dialog gets here. What was reviewed must still be what is stored, or the file changed under the dialog and nothing is trusted.
        """
        stored = self.store.load(workflow_id)
        same = replace(
            stored,
            trust=reviewed.trust,
            modified=reviewed.modified,
            trigger=replace(stored.trigger, enabled=reviewed.trigger.enabled),
        )
        if same != reviewed:
            raise ValueError(
                "The workflow changed on disk while it was being reviewed. Review it again."
            )
        self.store.set_trust(workflow_id)
        self._sync(workflow_id)
        return self.store.load(workflow_id)

    def start(self, workflow_id: str, *, step: bool = False) -> bool:
        """Begin a run on a daemon thread; False when this workflow already has a run of this editor or needs a review."""
        session = self.session(workflow_id)
        if session.state is not UiRunState.IDLE or self.needs_review(workflow_id):
            return False
        control = RunControl()
        if step:
            # Step from idle runs the first action and pauses before the second.
            with control.cond:
                control.steps = 1
        self._controls[workflow_id] = control
        session.begin()
        threading.Thread(
            target=self._work, args=(workflow_id, session, control, step), daemon=True
        ).start()
        return True

    def _work(
        self, workflow_id: str, session: RunSession, control: RunControl, step: bool
    ) -> None:
        def forward(event: events.Event) -> None:
            self._post(lambda: session.apply(event))

        outcome: RunOutcome | None = None
        failure: str | None = None
        try:
            outcome = self._run(
                workflow_id,
                registry=self.registry,
                trigger=Trigger.EDITOR,
                control=control,
                observers=[forward],
                start_paused=step,
                types=triggers.TYPE_RULES,
                store=self.store,
                runs=self.runs,
                answerer=DialogAnswerer(),
            )
        except (
            Exception
        ) as error:  # nothing may escape the worker thread; the status line shows it
            failure = str(error) or type(error).__name__
        self._post(lambda: self._done(workflow_id, session, outcome, failure))

    def _done(
        self,
        workflow_id: str,
        session: RunSession,
        outcome: RunOutcome | None,
        failure: str | None,
    ) -> None:
        self._controls.pop(workflow_id, None)
        if failure is not None or outcome is None:
            session.abort(failure or "The run did not start.")
        elif outcome.record is not None:
            # The stored record replaces the live log (FR-044).
            session.finish_with_record(outcome.record)
            record = outcome.record
            if (
                record.result is RunResult.SKIPPED
                and record.reason is Reason.ALREADY_RUNNING
            ):
                self._refused(workflow_id)
        if self._finished is not None:
            self._finished(workflow_id, session, outcome)

    def stop(self, workflow_id: str) -> None:
        """Stop the run of this editor (FR-016); the session shows `stopping` until `RunFinished`."""
        control = self._controls.get(workflow_id)
        session = self.session(workflow_id)
        if control is not None:
            session.request_stop()
            control.stop()

    def has_active(self) -> bool:
        """True while any run of this editor has a thread."""
        return bool(self._controls)

    def stop_all(self) -> None:
        for workflow_id in list(self._controls):
            self.stop(workflow_id)

    def stop_elsewhere(
        self, workflow_id: str, done: Callable[[StopResult], None] | None = None
    ) -> None:
        """Stop a run of another process (or any run) through the lock, on a worker thread because it waits for the run to end (R22).

        `done` runs on the main loop with the result.
        """

        def work() -> None:
            try:
                result = self._stop(workflow_id)
            except Exception:  # nothing may escape the worker thread
                result = StopResult.STILL_RUNNING
            if done is not None:
                self._post(lambda: done(result))

        threading.Thread(target=work, daemon=True).start()

    def resume(self, workflow_id: str) -> None:
        control = self._controls.get(workflow_id)
        if control is not None:
            control.resume()

    def answer_show_when_run(
        self, workflow_id: str, values: Mapping[str, SettingValue] | None
    ) -> None:
        """Answer the Show when run question: `values` are the settings changed for this run, None cancels (FR-053).

        The runner shows secret settings as `[hidden]`; that text must never go back as a value, or it would replace the saved secret.
        """
        control = self._controls.get(workflow_id)
        session = self.session(workflow_id)
        if control is None:
            return
        if values is None:
            control.answer_show_when_run(ShowAnswer.cancel())
            session.answered()
            session.request_stop()
            return
        safe = {k: v for k, v in values.items() if v != HIDDEN}
        control.answer_show_when_run(ShowAnswer.continue_with(safe))
        session.answered()

    def step(self, workflow_id: str) -> None:
        """While running: pause after the current action; while paused: run one action (FR-052)."""
        control = self._controls.get(workflow_id)
        if control is not None:
            control.step()


class Poller:
    """Calls `tick` every 2 seconds on the main loop while started (research R8); the window stops it while hidden."""

    def __init__(self, tick: Callable[[], None], seconds: int = 2) -> None:
        self._tick = tick
        self._seconds = seconds
        self._source: int | None = None

    @property
    def running(self) -> bool:
        return self._source is not None

    def start(self) -> None:
        if self._source is None:
            self._source = GLib.timeout_add_seconds(self._seconds, self._fire)

    def stop(self) -> None:
        if self._source is not None:
            GLib.source_remove(self._source)
            self._source = None

    def _fire(self) -> bool:
        self._tick()
        return True
