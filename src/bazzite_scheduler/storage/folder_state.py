"""Private baselines and recent starts for each Folder Action."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from bazzite_scheduler.engine.model import Workflow, is_uuid, parse_time
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.paths import state_home
from bazzite_scheduler.storage.schema import load_packaged, validate
from bazzite_scheduler.triggers.folder import (
    is_available,
    nearest_mount,
    new_names,
    stored_folder,
)


@dataclass(frozen=True)
class FolderState:
    folder: Path
    include_hidden: bool
    mount_point: Path | None
    names: frozenset[str] | None
    recent_runs: tuple[datetime, ...] = ()


def _parse(raw: Any) -> FolderState:
    if problem := validate(raw, load_packaged("folder-state-v1")):
        raise ValueError(str(problem))
    folder = Path(raw["folder"])
    mount = Path(raw["mount_point"]) if raw["mount_point"] is not None else None
    names = frozenset(raw["names"]) if raw["names"] is not None else None
    recent = tuple(parse_time(value) for value in raw["recent_runs"])
    if not folder.is_absolute() or (mount is None) != (names is None):
        raise ValueError("Invalid folder baseline.")
    if mount is not None and not folder.is_relative_to(mount):
        raise ValueError("Invalid folder mount point.")
    if names is not None and any(
        name in {".", ".."} or "/" in name or "\0" in name for name in names
    ):
        raise ValueError("Invalid file name in folder baseline.")
    if len(recent) > 10 or recent != tuple(sorted(recent)):
        raise ValueError("Invalid folder run times.")
    return FolderState(folder, raw["include_hidden"], mount, names, recent)


class FolderStateStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = (root if root is not None else state_home()) / "folders"

    def _path(self, workflow_id: str) -> Path:
        if not is_uuid(workflow_id):
            raise ValueError("Invalid workflow ID.")
        return self.root / f"{workflow_id}.json"

    def load(self, workflow_id: str) -> FolderState | None:
        path = self._path(workflow_id)
        try:
            return _parse(json.loads(path.read_text(encoding="utf-8")))
        except OSError, ValueError, RecursionError:
            return None

    def save(self, workflow_id: str, state: FolderState) -> None:
        raw = {
            "schema_version": 1,
            "folder": str(state.folder),
            "include_hidden": state.include_hidden,
            "mount_point": str(state.mount_point)
            if state.mount_point is not None
            else None,
            "names": sorted(state.names) if state.names is not None else None,
            "recent_runs": [moment.isoformat() for moment in state.recent_runs],
        }
        _parse(raw)
        write_atomic(
            self._path(workflow_id), json.dumps(raw, ensure_ascii=True).encode("ascii")
        )

    def list_ids(self) -> set[str]:
        try:
            return {
                path.stem
                for path in self.root.iterdir()
                if path.suffix == ".json" and is_uuid(path.stem)
            }
        except FileNotFoundError:
            return set()

    def delete(self, workflow_id: str) -> None:
        self._path(workflow_id).unlink(missing_ok=True)

    def reset(
        self,
        workflow: Workflow,
        *,
        ismount: Callable[[Path], bool] = os.path.ismount,
    ) -> FolderState:
        settings = stored_folder(workflow)
        folder = settings.path
        state = FolderState(folder, settings.include_hidden, None, None)
        mount = nearest_mount(folder, ismount=ismount)
        if mount is not None and is_available(folder, mount, ismount=ismount):
            try:
                with os.scandir(folder) as entries:
                    present = {entry.name for entry in entries}
            except OSError:
                pass
            else:
                if is_available(folder, mount, ismount=ismount):
                    names = new_names(
                        present, set(), include_hidden=settings.include_hidden
                    )
                    state = FolderState(
                        folder, settings.include_hidden, mount, frozenset(names)
                    )
        self.save(workflow.id, state)
        return state
