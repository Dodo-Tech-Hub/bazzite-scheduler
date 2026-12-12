"""Hand detected events to independent transient systemd runs."""

import getpass
import secrets
import sys
import unicodedata
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Protocol

from bazzite_scheduler.engine.model import (
    UUID_PATTERN,
    ItemList,
    Kind,
    Workflow,
)
from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.event_state import (
    EVENT_TOKEN,
    EventStateStore,
    PendingEvent,
)
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import probes, steam
from bazzite_scheduler.triggers.event_detect import (
    Occurrence,
    Readings,
    idle_events,
    idle_threshold_ms,
    needed_probes,
    step,
)
from bazzite_scheduler.triggers.event_model import (
    DriveRef,
    EventKind,
    EventSpec,
    parse_event_settings,
    watchable_workflows,
)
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
            occurrence.fingerprint,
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
    def pair(self) -> probes.ClockPair: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    def pair(self) -> probes.ClockPair:
        return probes.read_clocks()


class WakeMonitor:
    def __init__(self) -> None:
        self._previous: probes.ClockPair | None = None
        self._expires: datetime | None = None

    @property
    def pending(self) -> bool:
        return self._expires is not None

    def sample(
        self, pair: probes.ClockPair, now: datetime, *, watch_wake: bool
    ) -> bool:
        previous, self._previous = self._previous, pair
        slept = previous is not None and probes.sleep_gap(previous, pair) > 10
        if not watch_wake:
            self._expires = None
        elif slept:
            self._expires = now + timedelta(seconds=10)
        return slept

    def ready(self, now: datetime, connected: Callable[[], bool]) -> bool:
        if self._expires is not None and (now >= self._expires or connected()):
            self._expires = None
            return True
        return False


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
    workflows = (entry.workflow for entry in store.list() if entry.workflow is not None)
    return {workflow.id: workflow for workflow in watchable_workflows(workflows)}


POLL_SECONDS = 5


class _WorkflowReload:
    """Publish saved workflows on a separate clock from host event probes."""

    def __init__(self, store: WorkflowStore, clock: Clock) -> None:
        self.store = store
        self.clock = clock
        self.lock = Lock()
        self.workflows: dict[str, Workflow] = {}
        self.snapshot: tuple[int, tuple[tuple[str, int], ...]] | None = None
        self.next_read = float("-inf")
        self.failed = False

    def refresh(self) -> dict[str, Workflow]:
        with self.lock:
            tick = self.clock.pair().monotonic
            if tick >= self.next_read:
                self.next_read = tick + POLL_SECONDS
                snapshot = _snapshot(self.store.root)
                if snapshot != self.snapshot:
                    workflows = _watched_workflows(self.store)
                    if self.snapshot is None or workflows != self.workflows:
                        sys.stderr.write(
                            f"bazzite-scheduler: watching {len(workflows)} workflows.\n"
                        )
                    self.workflows, self.snapshot = workflows, snapshot
            return self.workflows

    def run(self, finished: Event, stop: Event) -> None:
        while not finished.is_set() and not stop.is_set():
            try:
                self.refresh()
            except OSError:
                self.failed = True
                stop.set()
                return
            with self.lock:
                delay = max(0.0, self.next_read - self.clock.pair().monotonic)
            finished.wait(delay)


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


class _ReadSystem:
    def __init__(self, net: Path = Path("/sys/class/net")) -> None:
        self._net = net
        self._drives: dict[Path, DriveRef] = {}
        self._idle_plan: tuple[EventSpec, ...] = ()
        self._idle_source = "none"
        self._idle_due: datetime | None = None
        self._idle_sample: tuple[int | None, bool] = (None, False)
        self._game_stamp: int | None = None
        self._game: tuple[str | None, str | None] = (None, None)
        self._wifi_key: tuple[str | None, tuple[tuple[str, str], ...]] | None = None
        self._wifi_checked: datetime | None = None
        self._wifi_name: str | None = None

    def reset_after_sleep(self) -> None:
        self._idle_due = None
        self._wifi_key = None

    def _read_game(self) -> tuple[str | None, str | None]:
        home = Path.home()
        try:
            stamp = (home / ".steam/registry.vdf").stat().st_mtime_ns
        except OSError:
            self._game_stamp = None
            self._game = (None, None)
            return self._game
        if stamp != self._game_stamp:
            self._game_stamp = stamp
            try:
                app_id = steam.running_app_id(home) or ""
                if app_id == self._game[0]:
                    return self._game
                name = (
                    steam.game_name(
                        app_id, steam.installed_games(home, Path("/run/media"))
                    )
                    if app_id
                    else None
                )
                self._game = (app_id, name)
            except OSError, ValueError:
                self._game = (None, None)
        return self._game

    def _read_wifi(
        self, route: str | None, now: datetime, *, periodic: bool
    ) -> str | None:
        states = []
        for wireless in self._net.glob("*/wireless"):
            try:
                state = (
                    (wireless.parent / "operstate").read_text(encoding="ascii").strip()
                )
            except OSError:
                state = ""
            states.append((wireless.parent.name, state))
        key = (route, tuple(sorted(states)))
        expired = self._wifi_checked is None or now - self._wifi_checked >= timedelta(
            minutes=1
        )
        if key != self._wifi_key or (periodic and expired):
            self._wifi_key, self._wifi_checked = key, now
            try:
                self._wifi_name = probes.active_wifi_name() or ""
            except bridge.HostError:
                self._wifi_name = None
        return self._wifi_name

    def _read_idle(
        self, events: tuple[EventSpec, ...], now: datetime
    ) -> tuple[int | None, bool]:
        if not events:
            self._idle_due = None
            return None, False
        source = probes.idle_source()
        if (
            events == self._idle_plan
            and source == self._idle_source
            and self._idle_due is not None
            and now < self._idle_due
        ):
            return self._idle_sample
        self._idle_plan, self._idle_source = events, source
        level = probes.idle_ms(source)
        inhibited = False
        delay = 5.0
        if level is not None:
            thresholds = [(event, idle_threshold_ms(event)) for event in events]
            reached = [
                (event, threshold)
                for event, threshold in thresholds
                if level >= threshold
            ]
            if any(not event.ignore_inhibitors for event, _ in reached):
                inhibited = probes.idle_inhibited(source) is True
            if not any(
                event.kind is EventKind.BACK_FROM_IDLE
                or (inhibited and not event.ignore_inhibitors)
                for event, _ in reached
            ):
                delay = max(
                    5.0,
                    min(
                        (
                            (threshold - level) / 1000
                            for _, threshold in thresholds
                            if threshold > level
                        ),
                        default=60.0,
                    ),
                )
                delay = min(delay, 60.0)
        self._idle_sample = (level, inhibited)
        self._idle_due = now + timedelta(seconds=delay)
        return self._idle_sample

    def _read_drives(self) -> Mapping[Path, DriveRef] | None:
        try:
            mounted = probes.mounted_drives(getpass.getuser())
            additions = mounted - self._drives.keys()
            identities = probes.drive_ids() if additions else {}
        except OSError, bridge.HostError:
            return None
        self._drives = {
            mount: (
                self._drives[mount]
                if mount in self._drives
                else identities.get(mount, DriveRef("", mount.name))
            )
            for mount in mounted
        }
        return self._drives

    def read(
        self, needs: frozenset[str], now: datetime, idle: tuple[EventSpec, ...] = ()
    ) -> Readings:
        has_network = "network" in needs or "wifi" in needs
        route = probes.default_route_interface() if has_network else None
        has_wifi = "wifi" in needs
        check_wifi = has_wifi or (
            route is not None and (self._net / route / "wireless").is_dir()
        )
        if check_wifi:
            wifi = self._read_wifi(route, now, periodic=has_wifi)
        else:
            self._wifi_key, self._wifi_checked, self._wifi_name = None, None, None
            wifi = None

        apps = None
        if "apps" in needs:
            with suppress(bridge.HostError):
                apps = probes.running_apps()
        game_id, name = self._read_game() if "game" in needs else (None, None)
        drives = None
        if "drives" in needs:
            drives = self._read_drives()
        else:
            self._drives = {}
        devices = None
        if "bluetooth" in needs:
            with suppress(bridge.HostError):
                devices = {
                    device.address: device.name
                    for device in probes.bluetooth_devices()
                    if device.connected
                }
        idle_ms, inhibited = self._read_idle(idle, now)
        return Readings(
            power=power_state() if "power" in needs else None,
            apps=apps,
            game_id=game_id,
            game_name=name,
            route_up=route is not None if has_network else None,
            wifi_name=wifi,
            idle_ms=idle_ms,
            inhibited=inhibited,
            drives=drives,
            bt_connected=devices,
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
    system = _ReadSystem()
    wake = WakeMonitor()
    reload = _WorkflowReload(store, clock)
    finished = Event()
    loader = Thread(target=reload.run, args=(finished, stop))
    workflows: dict[str, Workflow] | None = None
    needed: frozenset[str] = frozenset()
    idle: tuple[EventSpec, ...] = ()
    try:
        if not store.root.is_dir():
            raise FileNotFoundError("The workflows folder could not be read.")
        state.prune_pending(started)
        saved = state.read_watcher()
        watcher = replace(saved, started=started)
        state.write_watcher(watcher)
        sys.stderr.write("bazzite-scheduler: event watcher started.\n")
        reload.refresh()
        loader.start()
        session_pending = True
        while not stop.is_set():
            tick = clock.pair()
            reloaded = reload.refresh()
            if workflows is not reloaded:
                workflows = reloaded
                watched = tuple(workflows.values())
                needed = needed_probes(watched)
                idle = idle_events(watched)
            now = clock.now()
            slept = wake.sample(tick, now, watch_wake="wake" in needed)
            if slept:
                system.reset_after_sleep()
            current = system.read(needed, now, idle)
            if slept or wake.pending:
                previous = None

            def connected(route: bool | None = current.route_up) -> bool:
                return (
                    route
                    if route is not None
                    else probes.default_route_interface() is not None
                )

            if wake.ready(now, connected):
                current = replace(current, slept=True)
            if session_pending and "session" in needed:
                session_id = probes.graphical_session_id()
                session_pending = session_id is None
                if session_id and session_id != watcher.session_id:
                    # Record the session before dispatch so a crash cannot replay it.
                    watcher = replace(watcher, session_id=session_id)
                    state.write_watcher(watcher)
                    current = replace(current, session_start=probes.session_kind())
            else:
                session_pending = False
            occurrences, armed = step(
                previous, current, tuple(workflows.values()), watcher.armed
            )
            previous = current
            hits = dict(watcher.cooldown_hits)
            for occurrence in occurrences:
                workflow = workflows[occurrence.workflow_id]
                if stop.is_set() or reload.refresh().get(workflow.id) != workflow:
                    continue
                now = clock.now()
                if cooldown_blocks(workflow, now, state=state):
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
            # Keep five seconds between tick starts, including time spent working.
            stop.wait(
                max(0.0, POLL_SECONDS - (clock.pair().monotonic - tick.monotonic))
            )
    except OSError:
        reload.failed = True
    finally:
        finished.set()
        if loader.ident is not None:
            loader.join()
    if reload.failed:
        sys.stderr.write(
            "bazzite-scheduler: event watcher could not read or write its state.\n"
        )
        return 1
    return 0
