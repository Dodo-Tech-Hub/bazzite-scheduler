"""Private ScheduleState.last_start, last_end and boot_id from 004 data-model.md."""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from bazzite_scheduler.engine.model import UUID_PATTERN, format_time, parse_time
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.paths import state_home


@dataclass(frozen=True)
class ScheduleState:
    last_start: datetime | None = None
    last_end: datetime | None = None
    boot_id: str | None = None


class ScheduleStateStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root if root is not None else state_home() / "schedules"

    def _path(self, workflow_id: str) -> Path:
        if not UUID_PATTERN.fullmatch(workflow_id):
            raise ValueError("Invalid workflow ID.")
        return self.root / f"{workflow_id}.json"

    def read(self, workflow_id: str) -> ScheduleState:
        path = self._path(workflow_id)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return ScheduleState()
        return ScheduleState(
            last_start=parse_time(data["last_start"])
            if data.get("last_start") is not None
            else None,
            last_end=parse_time(data["last_end"])
            if data.get("last_end") is not None
            else None,
            boot_id=data.get("boot_id"),
        )

    def write(self, workflow_id: str, state: ScheduleState) -> None:
        data = {
            "last_start": format_time(state.last_start)
            if state.last_start is not None
            else None,
            "last_end": format_time(state.last_end)
            if state.last_end is not None
            else None,
            "boot_id": state.boot_id,
        }
        write_atomic(self._path(workflow_id), (json.dumps(data) + "\n").encode("utf-8"))

    def delete(self, workflow_id: str) -> None:
        self._path(workflow_id).unlink(missing_ok=True)

    def list_ids(self) -> tuple[str, ...]:
        try:
            return tuple(
                path.stem
                for path in sorted(self.root.iterdir())
                if path.suffix == ".json" and UUID_PATTERN.fullmatch(path.stem)
            )
        except FileNotFoundError:
            return ()
