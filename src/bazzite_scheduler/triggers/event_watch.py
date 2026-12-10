"""Hand detected events to independent transient systemd runs."""

import secrets
import sys
import unicodedata
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from typing import Protocol

from bazzite_scheduler.engine.model import (
    UUID_PATTERN,
    ItemList,
    Kind,
    Trust,
    Workflow,
    WorkflowType,
)
from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.event_state import (
    EVENT_TOKEN,
    EventStateStore,
    PendingEvent,
    WatcherState,
)
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import probes
from bazzite_scheduler.triggers.event_detect import (
    Occurrence,
    Readings,
    needed_probes,
    step,
)
from bazzite_scheduler.triggers.event_model import check, parse_event_settings
from bazzite_scheduler.triggers.power import power_state


def _clean_text(value: str) -> str:
    return "".join(
        char
        for char in value
        if unicodedata.category(char) not in {"Cc", "Cs", "Zl", "Zp"}
    )[:64]


def launch_run(
    occurrence: Occurrence,
    *,
    state: EventStateStore | None = None,
    now: datetime | None = None,
) -> None:
    """Write the occurrence, then invoke systemd with only its workflow ID and token."""
    if not UUID_PATTERN.fullmatch(occurrence.workflow_id):
        raise ValueError("Invalid workflow ID.")
    token = secrets.token_hex(16)
    if not EVENT_TOKEN.fullmatch(token):
        raise ValueError("Invalid event token.")
    state = state if state is not None else EventStateStore()
    fired = now if now is not None else datetime.now(UTC)
    items = occurrence.items
    if items.kind is Kind.TEXT:
        items = ItemList.of(Kind.TEXT, map(_clean_text, items.values))
    state.write_pending(
        token,
        PendingEvent(
            occurrence.workflow_id,
            occurrence.event_index,
            _clean_text(occurrence.label),
            {name: _clean_text(value) for name, value in occurrence.variables.items()},
            items,
            fired,
        ),
    )
    command = bridge.HostCommand(
        "systemd-run",
        (
            "--user",
            "--collect",
            "--quiet",
            f"--unit=bazzite-scheduler-run-{token}",
            "--",
            "/usr/bin/flatpak",
            "run",
            "--command=bazzite-scheduler",
            "io.github.dodotechhub.bazzitescheduler",
            "run",
            occurrence.workflow_id,
            "--trigger",
            "Event",
            "--event",
            token,
        ),
        timeout=10,
    )
    try:
        result = bridge.run(command)
        if result.exit_status:
            raise bridge.HostError(
                f"Could not launch event run (exit {result.exit_status})."
            )
    except bridge.HostError:
        with suppress(OSError):
            state.delete_pending(token)
        raise


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


def _snapshot(root: Path) -> tuple[int, tuple[tuple[str, int], ...]]:
    folder_mtime = root.stat().st_mtime_ns
    files = []
    for path in root.iterdir():
        if path.suffix != ".json" or not UUID_PATTERN.fullmatch(path.stem):
            continue
        try:
            files.append((path.name, path.stat().st_mtime_ns))
        except FileNotFoundError:
            continue
    return folder_mtime, tuple(sorted(files))


def _watched_workflows(store: WorkflowStore) -> dict[str, Workflow]:
    candidates = [
        workflow
        for entry in store.list()
        if (workflow := entry.workflow) is not None
        and workflow.type is WorkflowType.EVENT
        and workflow.trust is Trust.TRUSTED
        and workflow.trigger.enabled
    ]
    if not candidates:
        return {}
    caps = probes.capabilities()
    return {
        workflow.id: workflow for workflow in candidates if not check(workflow, caps)
    }


def cooldown_blocks(
    workflow: Workflow, now: datetime, *, state: EventStateStore | None = None
) -> bool:
    settings = parse_event_settings(workflow.trigger.extra["event"])
    if not settings.cooldown_minutes:
        return False
    state = state if state is not None else EventStateStore()
    last_start = state.read_run(workflow.id).last_start
    return last_start is not None and now - last_start < timedelta(
        minutes=settings.cooldown_minutes
    )


def watch(
    store: WorkflowStore,
    *,
    clock: Clock | None = None,
    launch: Callable[[Occurrence], None] | None = None,
    stop: Event | None = None,
    state: EventStateStore | None = None,
) -> int:
    """Poll workflows and hand off detected events until the stop flag is set."""
    clock = clock if clock is not None else SystemClock()
    stop = stop if stop is not None else Event()
    state = state if state is not None else EventStateStore()
    started = clock.now()
    previous: Readings | None = None
    workflows: dict[str, Workflow] = {}
    snapshot = None
    needed: frozenset[str] = frozenset()
    try:
        if not store.root.is_dir():
            raise FileNotFoundError("The workflows folder could not be read.")
        state.prune_pending(started)
        saved = state.read_watcher()
        watcher = WatcherState(saved.armed, saved.cooldown_hits, started)
        state.write_watcher(watcher)
        sys.stderr.write("bazzite-scheduler: event watcher started.\n")
        # ponytail: polling watcher, move the costly probes to D-Bus signals in ui/ if SC-005 fails on the test machine.
        while not stop.is_set():
            changed = _snapshot(store.root)
            if changed != snapshot:
                reloaded = _watched_workflows(store)
                if snapshot is None or reloaded != workflows:
                    sys.stderr.write(
                        f"bazzite-scheduler: watching {len(reloaded)} workflows.\n"
                    )
                workflows, snapshot = reloaded, changed
                needed = needed_probes(tuple(workflows.values()))
            current = Readings(power=power_state() if "power" in needed else None)
            occurrences, armed = step(
                previous, current, tuple(workflows.values()), watcher.armed
            )
            previous = current
            hits = dict(watcher.cooldown_hits)
            for occurrence in occurrences:
                now = clock.now()
                if cooldown_blocks(workflows[occurrence.workflow_id], now, state=state):
                    hits[occurrence.workflow_id] = (
                        hits.get(occurrence.workflow_id, 0) + 1
                    )
                    continue
                try:
                    if launch is None:
                        launch_run(occurrence, state=state, now=now)
                    else:
                        launch(occurrence)
                except (bridge.HostError, OSError, ValueError) as error:
                    sys.stderr.write(
                        f"bazzite-scheduler: could not launch event for {occurrence.workflow_id} "
                        f"({type(error).__name__}).\n"
                    )
                else:
                    sys.stderr.write(
                        f"bazzite-scheduler: launched {occurrence.workflow_id} "
                        f"for {_clean_text(occurrence.label)}.\n"
                    )
            updated = replace(watcher, armed=armed, cooldown_hits=hits)
            if updated != watcher:
                state.write_watcher(updated)
                watcher = updated
            stop.wait(5)
    except OSError:
        sys.stderr.write(
            "bazzite-scheduler: event watcher could not read or write its state.\n"
        )
        return 1
    return 0
