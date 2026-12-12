"""Private cooldown, watcher, pending event and Ask state for spec 007."""

import json
import os
import re
import stat
import time
import unicodedata
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from bazzite_scheduler.engine.model import (
    UUID_PATTERN,
    ItemList,
    Kind,
    format_time,
    parse_time,
)
from bazzite_scheduler.engine.variables import EVENT_VARIABLES
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.paths import state_home

EVENT_TOKEN = re.compile(r"[0-9a-f]{32}")
Answer = Literal["run", "skip"]


@dataclass(frozen=True)
class EventRunState:
    last_start: datetime | None = None


@dataclass(frozen=True)
class WatcherState:
    armed: Mapping[str, bool] = field(default_factory=dict)
    cooldown_hits: Mapping[str, int] = field(default_factory=dict)
    started: datetime | None = None
    session_id: str | None = None


@dataclass(frozen=True)
class PendingEvent:
    workflow_id: str
    event_index: int
    label: str
    variables: Mapping[str, str]
    items: ItemList
    fired: datetime
    fingerprint: str


def _read(path: Path, limit: int) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("State must be a regular file.")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("State file is too large.")
    return data


def _read_object(path: Path, limit: int = 1024 * 1024) -> dict[str, Any]:
    data = json.loads(_read(path, limit))
    if not isinstance(data, dict):
        raise ValueError("State must be a JSON object.")
    return data


def _write_object(path: Path, data: Mapping[str, object]) -> None:
    write_atomic(path, (json.dumps(dict(data)) + "\n").encode("utf-8"))


def _time(value: object) -> datetime:
    if isinstance(value, str):
        result = parse_time(value)
        if result.utcoffset() is not None:
            return result
    raise ValueError("State timestamp must include a time zone.")


def _time_or_none(value: datetime | None) -> str | None:
    return format_time(value) if value is not None else None


def _safe_text(value: object, limit: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= limit
        and all(
            unicodedata.category(char) not in {"Cc", "Cs", "Zl", "Zp"} for char in value
        )
    )


def _pending(data: dict[str, Any]) -> PendingEvent:
    if set(data) != {
        "workflow_id",
        "event_index",
        "label",
        "variables",
        "items",
        "fired",
        "fingerprint",
    }:
        raise ValueError("Invalid pending event fields.")
    workflow_id = data["workflow_id"]
    if not isinstance(workflow_id, str) or not UUID_PATTERN.fullmatch(workflow_id):
        raise ValueError("Invalid workflow ID.")
    index = data["event_index"]
    if type(index) is not int or not 0 <= index < 10:
        raise ValueError("Invalid event index.")
    fingerprint = data["fingerprint"]
    if not isinstance(fingerprint, str) or not re.fullmatch(
        r"[0-9a-f]{64}", fingerprint
    ):
        raise ValueError("Invalid event fingerprint.")
    label = data["label"]
    if not label or not _safe_text(label, 128):
        raise ValueError("Invalid event label.")
    variables = data["variables"]
    if not isinstance(variables, dict) or any(
        key not in EVENT_VARIABLES
        or not _safe_text(value, 128 if key == "event_name" else 64)
        for key, value in variables.items()
    ):
        raise ValueError("Invalid event variable.")
    items = data["items"]
    if not isinstance(items, dict) or set(items) != {"kind", "values"}:
        raise ValueError("Invalid event items.")
    kind, values = items["kind"], items["values"]
    if (
        not isinstance(values, list)
        or len(values) > 1
        or (kind not in ("file", "text") and (kind != "any" or values))
        or any(
            not _safe_text(value, 4096 if kind == "file" else 64) for value in values
        )
    ):
        raise ValueError("Invalid event items.")
    return PendingEvent(
        workflow_id,
        index,
        label,
        variables,
        ItemList.of(Kind(kind), values),
        _time(data["fired"]),
        fingerprint,
    )


class EventStateStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root if root is not None else state_home()
        self.events = self.root / "events"
        self.pending = self.events / "pending"

    def _run_path(self, workflow_id: str) -> Path:
        if not UUID_PATTERN.fullmatch(workflow_id):
            raise ValueError("Invalid workflow ID.")
        return self.events / f"{workflow_id}.json"

    def _token_path(self, token: str, *, answer: bool = False) -> Path:
        if not EVENT_TOKEN.fullmatch(token):
            raise ValueError("Invalid event token.")
        return self.root / "asks" / token if answer else self.pending / f"{token}.json"

    def read_run(self, workflow_id: str) -> EventRunState:
        path = self._run_path(workflow_id)
        try:
            last_start = _read_object(path).get("last_start")
            return EventRunState(_time(last_start) if last_start is not None else None)
        except OSError, ValueError, RecursionError:
            return EventRunState()

    def write_run(self, workflow_id: str, state: EventRunState) -> None:
        _write_object(
            self._run_path(workflow_id), {"last_start": _time_or_none(state.last_start)}
        )

    def delete_run(self, workflow_id: str) -> None:
        self._run_path(workflow_id).unlink(missing_ok=True)

    def read_watcher(self) -> WatcherState:
        try:
            data = _read_object(self.events / "watcher.json")
            armed = data["armed"]
            cooldown_hits = data["cooldown_hits"]
            if not isinstance(armed, dict) or any(
                type(value) is not bool for value in armed.values()
            ):
                return WatcherState()
            if not isinstance(cooldown_hits, dict) or any(
                not UUID_PATTERN.fullmatch(key) or type(value) is not int or value < 0
                for key, value in cooldown_hits.items()
            ):
                return WatcherState()
            started = data["started"]
            session_id = data.get("session_id")
            return WatcherState(
                armed,
                cooldown_hits,
                _time(started) if started is not None else None,
                session_id if isinstance(session_id, str) else None,
            )
        except OSError, ValueError, KeyError, RecursionError:
            return WatcherState()

    def write_watcher(self, state: WatcherState) -> None:
        _write_object(
            self.events / "watcher.json",
            {
                "armed": dict(state.armed),
                "cooldown_hits": dict(state.cooldown_hits),
                "started": _time_or_none(state.started),
                "session_id": state.session_id,
            },
        )

    def read_pending(self, token: str) -> PendingEvent | None:
        path = self._token_path(token)
        try:
            return _pending(_read_object(path, 64 * 1024))
        except OSError, ValueError, RecursionError:
            return None

    def write_pending(self, token: str, event: PendingEvent) -> None:
        data = {
            "workflow_id": event.workflow_id,
            "event_index": event.event_index,
            "label": event.label,
            "variables": dict(event.variables),
            "items": {
                "kind": event.items.kind.value,
                "values": list(event.items.values),
            },
            "fired": format_time(event.fired),
            "fingerprint": event.fingerprint,
        }
        _pending(data)
        _write_object(self._token_path(token), data)

    def delete_pending(self, token: str) -> None:
        self._token_path(token).unlink(missing_ok=True)

    def consume_pending(self, token: str, workflow_id: str) -> PendingEvent | None:
        event = self.read_pending(token)
        if event is None or event.workflow_id != workflow_id:
            return None
        try:
            self._token_path(token).unlink()
        except OSError:
            return None
        return event

    def prune_pending(self, now: datetime) -> None:
        cutoff = (now - timedelta(hours=1)).timestamp()
        for path in self.pending.glob("*.json"):
            if not EVENT_TOKEN.fullmatch(path.stem):
                continue
            try:
                info = path.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_mtime < cutoff:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                continue

    def read_answer(self, token: str) -> Answer | None:
        path = self._token_path(token, answer=True)
        try:
            data = _read(path, 4)
        except OSError, ValueError:
            return None
        if data == b"run":
            return "run"
        if data == b"skip":
            return "skip"
        return None

    def write_answer(self, token: str, answer: Answer) -> None:
        if answer not in ("run", "skip"):
            raise ValueError("Invalid answer.")
        write_atomic(self._token_path(token, answer=True), answer.encode("ascii"))

    def delete_answer(self, token: str) -> None:
        self._token_path(token, answer=True).unlink(missing_ok=True)

    def _waiting_path(self, workflow_id: str) -> Path:
        if not UUID_PATTERN.fullmatch(workflow_id):
            raise ValueError("Invalid workflow ID.")
        return self.root / "asks" / f"{workflow_id}.waiting"

    def write_waiting(self, workflow_id: str, token: str) -> None:
        if not EVENT_TOKEN.fullmatch(token):
            raise ValueError("Invalid event token.")
        write_atomic(self._waiting_path(workflow_id), token.encode("ascii"))

    def delete_waiting(self, workflow_id: str) -> None:
        self._waiting_path(workflow_id).unlink(missing_ok=True)

    def submit_answer(self, target: str) -> bool:
        token, _, answer = target.partition("/")
        if not EVENT_TOKEN.fullmatch(token) or answer not in ("run", "skip"):
            return False
        waiting = None
        for marker in (self.root / "asks").glob("*.waiting"):
            if not UUID_PATTERN.fullmatch(marker.stem):
                continue
            try:
                if time.time() - marker.lstat().st_mtime < 180 and _read(
                    marker, 32
                ) == token.encode("ascii"):
                    waiting = marker
                    break
            except OSError, ValueError:
                continue
        if waiting is None:
            return False

        path = self._token_path(token, answer=True)
        try:
            descriptor = os.open(
                path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
            )
        except OSError:
            return False
        try:
            with os.fdopen(descriptor, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(answer.encode("ascii"))
            if _read(waiting, 32) == token.encode("ascii"):
                return True
        except OSError, ValueError:
            pass
        with suppress(OSError):
            path.unlink(missing_ok=True)
        return False
