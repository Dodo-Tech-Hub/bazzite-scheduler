"""Settle, run, and remember the batches delivered by a Folder Action."""

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

from bazzite_scheduler.engine.events import ActionFinished, Event, RunStarted
from bazzite_scheduler.engine.hooks import Quiet, RunWith, Skip, StartDecision
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import (
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trust,
    Workflow,
    WorkflowType,
)
from bazzite_scheduler.engine.runner import desktop_available
from bazzite_scheduler.storage.folder_state import FolderState, FolderStateStore
from bazzite_scheduler.storage.workflows import (
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.triggers import unit_sync
from bazzite_scheduler.triggers.automatic import notify_run_started, pre_run
from bazzite_scheduler.triggers.failure_notice import send_run_failed
from bazzite_scheduler.triggers.folder import (
    FolderSettings,
    is_available,
    is_ignored,
    new_names,
    signature,
    stored_folder,
)


@dataclass(frozen=True)
class _Candidate:
    first_seen: float
    changed: float
    signature: tuple[int, ...] | None


class FolderRunHooks:
    def __init__(
        self,
        *,
        store: WorkflowStore | None = None,
        state: FolderStateStore | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        ismount: Callable[[Path], bool] = os.path.ismount,
        can_ask: bool = True,
    ) -> None:
        self.store = store if store is not None else WorkflowStore()
        self.state = state if state is not None else FolderStateStore()
        self.clock = clock
        self.sleep = sleep
        self.ismount = ismount
        self.can_ask = can_ask
        self._given_up: set[str] = set()
        self._batch: set[str] = set()
        self._outputs: set[str] = set()
        self._started = False
        self._settings: FolderSettings | None = None
        self._mount: Path | None = None
        self._workflow: Workflow | None = None

    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        self._batch.clear()
        self._outputs.clear()
        self._started = False
        self._settings = None
        self._workflow = None
        if not self._active(workflow):
            return self._inactive(workflow)
        settings = stored_folder(workflow)
        folder = settings.path
        state = self.state.load(workflow.id)
        if state is not None and (state.folder, state.include_hidden) != (
            folder,
            settings.include_hidden,
        ):
            state = None
        mount = state.mount_point if state is not None else None
        waiting_since = self.clock()
        candidates: dict[str, _Candidate] = {}
        last_arrival = waiting_since
        given_up_count = 0

        while True:
            if not self._still_active(workflow, settings):
                return self._inactive(workflow)
            current_time = self.clock()
            if not is_available(folder, mount, ismount=self.ismount):
                if current_time - waiting_since >= settings.settle_seconds:
                    return Quiet(
                        f'"{workflow.name}" cannot see its folder ({folder}); nothing to do.'
                    )
                self.sleep(1.0)
                continue

            if state is None or state.names is None:
                self.state.reset(workflow, ismount=self.ismount)
                return Quiet(
                    f'"{workflow.name}" remembered the current contents of its folder.'
                )

            try:
                with os.scandir(folder) as entries:
                    present = {entry.name for entry in entries}
            except OSError:
                return Quiet(
                    f'"{workflow.name}" cannot see its folder ({folder}); nothing to do.'
                )
            if not is_available(folder, mount, ismount=self.ismount):
                self.sleep(1.0)
                continue
            remembered = state.names & present
            if remembered != state.names:
                state = replace(state, names=remembered)
                self.state.save(workflow.id, state)
            new = (
                new_names(present, remembered, include_hidden=settings.include_hidden)
                - self._given_up
            )
            if new - candidates.keys():
                last_arrival = current_time
            candidates = {
                name: candidate for name, candidate in candidates.items() if name in new
            }
            ready: set[str] = set()
            for name in new:
                previous = candidates.get(name)
                try:
                    item_signature = signature(folder / name)
                except OSError:
                    item_signature = None
                first = previous.first_seen if previous is not None else current_time
                changed = current_time
                if previous is not None and item_signature == previous.signature:
                    changed = previous.changed
                candidates[name] = _Candidate(first, changed, item_signature)
                if (
                    item_signature is not None
                    and current_time - changed >= settings.settle_seconds
                ):
                    ready.add(name)
                elif current_time - first >= 600:
                    self._given_up.add(name)
                    del candidates[name]
                    given_up_count += 1

            if ready and current_time - last_arrival >= settings.settle_seconds:
                started_at = now + timedelta(seconds=current_time - waiting_since)
                decision = pre_run(
                    workflow,
                    started_at,
                    can_ask=self.can_ask and desktop_available(),
                    trigger_line=f"Folder changed: {folder}",
                )
                if decision is not None:
                    return decision
                if not self._still_active(workflow, settings):
                    return self._inactive(workflow)
                if not is_available(folder, mount, ismount=self.ismount):
                    return Quiet(
                        f'"{workflow.name}" cannot see its folder ({folder}); nothing to do.'
                    )
                cutoff = started_at - timedelta(seconds=60)
                if len(self._recent_runs(state, cutoff)) >= 10:
                    self.store.update_fields(workflow.id, enabled=False)
                    workflows = [
                        entry.workflow
                        for entry in self.store.list()
                        if entry.workflow is not None
                    ]
                    unit_sync.sync(workflows, only=workflow.id)
                    return Skip(Reason.LOOP_GUARD, "Paused: it kept triggering itself.")
                self._settings, self._mount, self._workflow = settings, mount, workflow
                self._batch = ready
                return RunWith(
                    ItemList.of(
                        Kind.FILE, [str(folder / name) for name in sorted(ready)]
                    )
                )
            if not candidates:
                if given_up_count:
                    return Quiet(
                        f'"{workflow.name}" left out {given_up_count} items that kept changing for 10 minutes.'
                    )
                return Quiet(f'"{workflow.name}" found nothing new in its folder.')
            self.sleep(1.0)

    @staticmethod
    def _active(workflow: Workflow) -> bool:
        return (
            workflow.type is WorkflowType.FOLDER_ACTION
            and workflow.trust is Trust.TRUSTED
            and bool(workflow.trigger.enabled)
            and workflow.trigger.folder is not None
        )

    @staticmethod
    def _inactive(workflow: Workflow) -> Quiet:
        return Quiet(f'"{workflow.name}" has no active folder watch; nothing to do.')

    def _still_active(self, workflow: Workflow, settings: FolderSettings) -> bool:
        try:
            current = self.store.load(workflow.id)
        except OSError, WorkflowLoadError, WorkflowNotFound:
            return False
        return (
            self._active(current)
            and stored_folder(current) == settings
            and current.trigger.extra == workflow.trigger.extra
        )

    @staticmethod
    def _recent_runs(state: FolderState, cutoff: datetime) -> tuple[datetime, ...]:
        return tuple(moment for moment in state.recent_runs if moment >= cutoff)

    def _current_state(
        self, workflow: Workflow, settings: FolderSettings
    ) -> FolderState | None:
        if not self._still_active(workflow, settings):
            return None
        state = self.state.load(workflow.id)
        if (
            state is not None
            and state.names is not None
            and (state.folder, state.include_hidden, state.mount_point)
            == (settings.path, settings.include_hidden, self._mount)
        ):
            return state
        return None

    def on_event(self, event: Event) -> None:
        settings, workflow = self._settings, self._workflow
        if settings is None or workflow is None:
            return
        if isinstance(event, RunStarted):
            self._started = True
            state = self._current_state(workflow, settings)
            if state is not None:
                recent = self._recent_runs(state, event.time - timedelta(seconds=60))
                starts = tuple(sorted((*recent, event.time)))[-10:]
                self.state.save(workflow.id, replace(state, recent_runs=starts))
            notify_run_started(workflow, f"Folder changed: {settings.path}")
        elif isinstance(event, ActionFinished) and event.output.kind is Kind.FILE:
            for value in event.output.values:
                path = Path(value)
                if path.parent == settings.path and not is_ignored(
                    path.name, include_hidden=settings.include_hidden
                ):
                    self._outputs.add(path.name)

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool:
        record, settings = outcome.record, self._settings
        if record is not None and record.reason is Reason.LOOP_GUARD:
            send_run_failed(workflow, record)
            return False
        if (
            record is not None
            and record.result is RunResult.FAILED
            and workflow.trigger.notify_on_failure
        ):
            send_run_failed(workflow, record)
        if not self._started or settings is None:
            return False
        state = self._current_state(workflow, settings)
        if state is None or state.names is None:
            return False
        remembered = state.names | self._batch | self._outputs
        self.state.save(workflow.id, replace(state, names=remembered))
        return True
