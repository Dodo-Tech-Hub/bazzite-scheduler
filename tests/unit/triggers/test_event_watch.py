"""The polling watcher detects live edits and launches only eligible workflows."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Thread

import pytest

from bazzite_scheduler.engine.model import Trust, Workflow
from bazzite_scheduler.storage.event_state import EventRunState, EventStateStore
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import event_watch, probes
from bazzite_scheduler.triggers.event_detect import Occurrence
from bazzite_scheduler.triggers.power import PowerState
from tests.unit.triggers.test_event_detect_changes import _workflow

NOW = datetime(2026, 12, 10, tzinfo=UTC)
FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")


class Clock:
    now_value = NOW

    def now(self) -> datetime:
        return self.now_value

    def pair(self) -> probes.ClockPair:
        seconds = (self.now_value - NOW).total_seconds()
        return probes.ClockPair(seconds, seconds)


class Ticks(Event):
    def __init__(
        self, clock: Clock, limit: int, on_wait: Callable[[int], None] = lambda _: None
    ) -> None:
        super().__init__()
        self.clock = clock
        self.limit = limit
        self.on_wait = on_wait
        self.count = 0
        self.delays: list[float] = []

    def wait(self, timeout: float | None = None) -> bool:
        assert timeout is not None
        self.delays.append(timeout)
        self.count += 1
        self.clock.now_value += timedelta(seconds=timeout)
        self.on_wait(self.count)
        if self.count == self.limit:
            self.set()
        return self.is_set()


def _save_workflow(store: WorkflowStore, *, cooldown: int = 0) -> Workflow:
    workflow = store.load_path(FIXTURE)
    extra = dict(workflow.trigger.extra)
    extra["event"] = {**extra["event"], "cooldown_minutes": cooldown}
    workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extra))
    store.save(workflow)
    return workflow


@pytest.mark.parametrize("minutes", [0, 1, 5, 10, 30, 60])
def test_cooldown_uses_last_start_and_expires_at_boundary(
    tmp_path: Path, minutes: int
) -> None:
    workflow = _save_workflow(WorkflowStore(tmp_path / "workflows"), cooldown=minutes)
    state = EventStateStore(tmp_path / "state")
    assert not event_watch.cooldown_blocks(workflow, NOW, state=state)
    state.write_run(workflow.id, EventRunState(NOW))
    assert event_watch.cooldown_blocks(workflow, NOW, state=state) is bool(minutes)
    assert not event_watch.cooldown_blocks(
        workflow, NOW + timedelta(minutes=minutes), state=state
    )


def test_watcher_reloads_edits_and_ignores_never_enabled_workflows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = WorkflowStore(tmp_path / "workflows")
    state = EventStateStore(tmp_path / "state")
    workflow = _save_workflow(store)
    store.save(
        replace(
            workflow, id="00700000-0000-4000-8000-000000000099", trust=Trust.UNTRUSTED
        )
    )
    clock = Clock()
    levels = iter((22, 19, 28, 18))
    sampled: list[int] = []

    def read_power() -> PowerState:
        level = next(levels)
        sampled.append(level)
        return PowerState(True, False, level)

    monkeypatch.setattr(event_watch, "power_state", read_power)
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(True, False, False, False, "none", "desktop"),
    )
    launched: list[Occurrence] = []

    def pause_after_first_launch(tick: int) -> None:
        if tick == 2:
            store.update_fields(workflow.id, enabled=False)

    stop = Ticks(clock, 4, pause_after_first_launch)
    assert (
        event_watch.watch(
            store, clock=clock, launch=launched.append, stop=stop, state=state
        )
        == 0
    )

    assert [event.workflow_id for event in launched] == [workflow.id]
    assert sampled == [22, 19]
    assert state.read_watcher().started == NOW
    assert state.read_watcher().armed == {}
    log = capsys.readouterr().err
    assert "event watcher started" in log
    assert "watching 0 workflows" in log


def test_cooldown_blocks_launch_and_restart_sets_a_fresh_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = WorkflowStore(tmp_path / "workflows")
    state = EventStateStore(tmp_path / "state")
    workflow = _save_workflow(store, cooldown=5)
    state.write_run(workflow.id, EventRunState(NOW - timedelta(minutes=1)))
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(True, False, False, False, "none", "desktop"),
    )
    levels = iter((23, 19, 17))
    monkeypatch.setattr(
        event_watch, "power_state", lambda: PowerState(True, False, next(levels))
    )
    launched: list[Occurrence] = []
    clock = Clock()
    for ticks in (2, 1):
        assert (
            event_watch.watch(
                store,
                clock=clock,
                launch=launched.append,
                stop=Ticks(clock, ticks),
                state=state,
            )
            == 0
        )
    assert not launched
    assert state.read_watcher().cooldown_hits == {workflow.id: 1}
    assert RunRecordStore().list(workflow.id) == []
    assert list(state.read_watcher().armed.values()) == [False]


def test_session_runs_once_across_restarts_and_again_on_login(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = WorkflowStore(tmp_path / "workflows")
    store.save(_workflow({"kind": "session_started", "session": "desktop"}))
    state = EventStateStore(tmp_path / "state")
    sessions = iter([None, "a" * 32, "a" * 32, "b" * 32])
    monkeypatch.setattr(probes, "graphical_session_id", lambda: next(sessions))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    launched: list[Occurrence] = []
    clock = Clock()
    for expected in (1, 1, 2):
        assert (
            event_watch.watch(
                store,
                clock=clock,
                launch=launched.append,
                stop=Ticks(clock, 2),
                state=state,
            )
            == 0
        )
        assert len(launched) == expected


def test_watcher_returns_one_when_store_is_missing(tmp_path: Path) -> None:
    assert event_watch.watch(WorkflowStore(tmp_path / "missing")) == 1


def test_poll_interval_includes_probe_and_dispatch_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = WorkflowStore(tmp_path / "workflows")
    _save_workflow(store)
    state = EventStateStore(tmp_path / "state")
    clock = Clock()
    stop = Ticks(clock, 3)
    samples = iter(((22, 2), (19, 2), (22, 6)))
    sample_times: list[float] = []

    def read_power() -> PowerState:
        level, elapsed = next(samples)
        sample_times.append(clock.pair().monotonic)
        clock.now_value += timedelta(seconds=elapsed)
        return PowerState(True, False, level)

    def launch(_occurrence: Occurrence) -> None:
        clock.now_value += timedelta(seconds=1)

    monkeypatch.setattr(event_watch, "power_state", read_power)
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(True, False, False, False, "none", "desktop"),
    )

    assert (
        event_watch.watch(store, clock=clock, launch=launch, stop=stop, state=state)
        == 0
    )
    assert sample_times == [0, 5, 10]
    assert stop.delays == [3, 2, 0]


def test_reload_continues_while_a_host_probe_is_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = WorkflowStore(tmp_path / "workflows")
    workflow = _save_workflow(store)
    state = EventStateStore(tmp_path / "state")
    entered_probe = Event()
    release_probe = Event()
    reloaded_pause = Event()
    stop = Event()
    levels = iter((22, 19))
    launched: list[Occurrence] = []
    results: list[int] = []
    original = event_watch._watched_workflows

    def read_power() -> PowerState:
        level = next(levels)
        if level == 19:
            entered_probe.set()
            assert release_probe.wait(2)
        return PowerState(True, False, level)

    def reload_workflows(workflows: WorkflowStore) -> dict[str, Workflow]:
        watched = original(workflows)
        if not watched:
            reloaded_pause.set()
        return watched

    monkeypatch.setattr(event_watch, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(event_watch, "power_state", read_power)
    monkeypatch.setattr(event_watch, "_watched_workflows", reload_workflows)
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(True, False, False, False, "none", "desktop"),
    )

    def run() -> None:
        results.append(
            event_watch.watch(store, state=state, stop=stop, launch=launched.append)
        )

    watcher = Thread(target=run)
    watcher.start()
    try:
        assert entered_probe.wait(2)
        store.update_fields(workflow.id, enabled=False)
        assert reloaded_pause.wait(2)
        release_probe.set()
        # Wait for the blocked tick to finish and publish its battery arm state.
        for _ in range(200):
            if not state.read_watcher().armed:
                break
            Event().wait(0.01)
        assert not state.read_watcher().armed
    finally:
        stop.set()
        release_probe.set()
        watcher.join(2)
    assert results == [0]
    assert launched == []
