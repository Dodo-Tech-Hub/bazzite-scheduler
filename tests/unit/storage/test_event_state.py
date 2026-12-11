"""Durable, private event state and validation at the event handoff."""

import json
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.storage.event_state import (
    EventRunState,
    EventStateStore,
    PendingEvent,
    WatcherState,
)

WORKFLOW = "00700000-0000-4000-8000-000000000001"
TOKEN = "01" * 16
NOW = datetime(2026, 12, 10, tzinfo=UTC)
PENDING = PendingEvent(
    WORKFLOW,
    0,
    "App opened: Calculator",
    {"event_app_name": "Calculator"},
    ItemList.of(Kind.TEXT, ["Calculator"]),
    NOW,
    "1" * 64,
)


def test_state_round_trips_and_deletes(tmp_path: Path) -> None:
    store = EventStateStore(tmp_path)
    run = EventRunState(NOW)
    watcher = WatcherState({f"{WORKFLOW}/0/hash": True}, {WORKFLOW: 2}, NOW)
    assert store.read_run(WORKFLOW) == EventRunState()
    assert store.read_watcher() == WatcherState()
    assert store.read_pending(TOKEN) is None
    assert store.read_answer(TOKEN) is None

    store.write_run(WORKFLOW, run)
    store.write_watcher(watcher)
    store.write_pending(TOKEN, PENDING)
    store.write_answer(TOKEN, "skip")
    assert store.read_run(WORKFLOW) == run
    assert store.read_watcher() == watcher
    assert store.read_pending(TOKEN) == PENDING
    assert store.read_answer(TOKEN) == "skip"
    assert len(files := list(tmp_path.rglob("*"))) > 4
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in files if path.is_file())

    store.delete_run(WORKFLOW)
    store.delete_pending(TOKEN)
    store.delete_answer(TOKEN)
    assert store.read_run(WORKFLOW) == EventRunState()
    assert store.read_pending(TOKEN) is None
    assert store.read_answer(TOKEN) is None


@pytest.mark.parametrize("value", ["a" * 65, "one\ntwo", "one\0two"])
def test_pending_rejects_unsafe_names(tmp_path: Path, value: str) -> None:
    store = EventStateStore(tmp_path)
    store.write_pending(TOKEN, PENDING)
    path = tmp_path / "events" / "pending" / f"{TOKEN}.json"
    saved = path.read_bytes()
    bad = replace(PENDING, variables={"event_app_name": value})
    with pytest.raises(ValueError, match="event variable"):
        store.write_pending(TOKEN, bad)
    assert path.read_bytes() == saved
    data = json.loads(saved)
    data["variables"]["event_app_name"] = value
    path.write_text(json.dumps(data))
    assert store.read_pending(TOKEN) is None


def test_pending_rejects_invalid_shape_and_symlink(tmp_path: Path) -> None:
    store = EventStateStore(tmp_path)
    store.write_pending(TOKEN, PENDING)
    path = tmp_path / "events" / "pending" / f"{TOKEN}.json"
    copy = tmp_path / "copy.json"
    copy.write_bytes(path.read_bytes())
    path.write_text('{"event_index": true}')
    assert store.read_pending(TOKEN) is None
    path.unlink()
    path.symlink_to(copy)
    assert store.read_pending(TOKEN) is None


def test_invalid_ids_cannot_escape_state_folders(tmp_path: Path) -> None:
    store = EventStateStore(tmp_path)
    with pytest.raises(ValueError, match="workflow ID"):
        store.delete_run("../watcher")
    with pytest.raises(ValueError, match="token"):
        store.write_pending("../watcher", PENDING)
    with pytest.raises(ValueError, match="token"):
        store.read_answer(TOKEN + "\n")


def test_cleanup_removes_only_stale_pending_event_files(tmp_path: Path) -> None:
    store = EventStateStore(tmp_path)
    fresh = "02" * 16
    store.write_pending(TOKEN, PENDING)
    store.write_pending(fresh, PENDING)
    folder = tmp_path / "events" / "pending"
    unrelated = folder / "unrelated.json"
    unrelated.touch()
    for name, age in (
        (f"{TOKEN}.json", 61),
        (f"{fresh}.json", 59),
        (unrelated.name, 90),
    ):
        timestamp = (NOW - timedelta(minutes=age)).timestamp()
        os.utime(folder / name, (timestamp, timestamp))

    store.prune_pending(NOW)

    assert store.read_pending(TOKEN) is None
    assert store.read_pending(fresh) == PENDING
    assert unrelated.exists()


def test_pending_without_fingerprint_is_ignored(tmp_path: Path) -> None:
    store = EventStateStore(tmp_path)
    store.write_pending(TOKEN, PENDING)
    path = tmp_path / "events" / "pending" / f"{TOKEN}.json"
    data = json.loads(path.read_text())
    del data["fingerprint"]
    path.write_text(json.dumps(data))

    assert store.consume_pending(TOKEN, WORKFLOW) is None
