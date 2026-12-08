"""Workflow files: load, save, list, delete (FR-003, FR-004, FR-008, FR-011)."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from bazzite_scheduler.engine.model import (
    Action,
    TriggerSettings,
    Trust,
    Variable,
    Workflow,
    WorkflowType,
    format_time,
    is_uuid,
)
from bazzite_scheduler.storage import schema
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.paths import data_home
from bazzite_scheduler.storage.runs import RunRecordStore

TRIGGER_FIELDS = ("enabled", "notify_on_failure", "schedule", "folder", "desktop")


class WorkflowNotFound(Exception):  # noqa: N818
    """No stored workflow has this id."""


class WorkflowLoadError(Exception):
    """A workflow file cannot be loaded.

    `problem` is the short plain-language reason (shown by `list`), `str()` is the full one-line message (shown by `run`).
    """

    def __init__(self, problem: str, message: str | None = None) -> None:
        super().__init__(message or f"This workflow file is not valid: {problem}.")
        self.problem = problem


@dataclass(frozen=True)
class StoredWorkflow:
    id: str
    workflow: Workflow | None
    error: str | None
    modified: str | None


def _copy_value(value: Any) -> Any:
    return list(value) if isinstance(value, list | tuple) else value


def workflow_to_dict(workflow: Workflow) -> dict[str, Any]:
    trigger: dict[str, Any] = {}
    settings = workflow.trigger
    for name in TRIGGER_FIELDS:
        value = getattr(settings, name)
        if value is not None:
            trigger[name] = dict(value) if isinstance(value, Mapping) else value
    trigger.update(settings.extra)
    return {
        "schema_version": workflow.schema_version,
        "id": workflow.id,
        "name": workflow.name,
        "type": workflow.type.value,
        "timeout_seconds": workflow.timeout_seconds,
        "trust": workflow.trust.value,
        "variables": [
            {"name": v.name, "value": v.value, "secret": v.secret}
            for v in workflow.variables
        ],
        "actions": [_action_to_dict(a) for a in workflow.actions],
        "trigger": trigger,
        "created": workflow.created,
        "modified": workflow.modified,
    }


def _action_to_dict(action: Action) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": action.id,
        "definition": action.definition,
        "definition_version": action.definition_version,
    }
    if action.title is not None:
        data["title"] = action.title
    data["settings"] = {k: _copy_value(v) for k, v in action.settings.items()}
    data["ignore_input"] = action.ignore_input
    data["disabled"] = action.disabled
    data["show_when_run"] = action.show_when_run
    return data


def workflow_from_dict(
    data: dict[str, Any],
    *,
    source_path: Path | None = None,
    in_store: bool = False,
    loaded_from_version: int | None = None,
) -> Workflow:
    """Build a Workflow from a document that already passed the schema."""
    raw_trigger: dict[str, Any] = data["trigger"]
    trigger = TriggerSettings(
        **{name: raw_trigger.get(name) for name in TRIGGER_FIELDS},
        extra={k: v for k, v in raw_trigger.items() if k not in TRIGGER_FIELDS},
    )
    return Workflow(
        schema_version=data["schema_version"],
        id=data["id"],
        name=data["name"],
        type=WorkflowType(data["type"]),
        timeout_seconds=data["timeout_seconds"],
        trust=Trust(data["trust"]),
        variables=tuple(
            Variable(v["name"], v["value"], v["secret"]) for v in data["variables"]
        ),
        actions=tuple(
            Action(
                id=a["id"],
                definition=a["definition"],
                definition_version=a["definition_version"],
                title=a.get("title"),
                settings=a["settings"],
                ignore_input=a["ignore_input"],
                disabled=a["disabled"],
                show_when_run=a["show_when_run"],
            )
            for a in data["actions"]
        ),
        trigger=trigger,
        created=data["created"],
        modified=data["modified"],
        source_path=source_path,
        in_store=in_store,
        loaded_from_version=loaded_from_version
        if loaded_from_version is not None
        else data["schema_version"],
    )


def _now() -> str:
    return format_time(datetime.now().astimezone())


class WorkflowStore:
    def __init__(
        self, root: Path | None = None, runs: RunRecordStore | None = None
    ) -> None:
        self.root = root if root is not None else data_home() / "workflows"
        self.runs = runs if runs is not None else RunRecordStore()

    def path(self, id: str) -> Path:
        if not is_uuid(id):
            raise WorkflowNotFound(f"No workflow has the id {id!r}.")
        return self.root / f"{id}.json"

    def _read(self, path: Path, *, in_store: bool = True) -> Workflow:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:
            raise WorkflowLoadError(
                f"The file cannot be read: {error.strerror}"
            ) from error
        except UnicodeDecodeError as error:
            raise WorkflowLoadError("The file is not valid UTF-8 text.") from error
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise WorkflowLoadError(
                f"Line {error.lineno}, column {error.colno}: {error.msg}"
            ) from error
        problem = schema.validate(data, schema.load_packaged("workflow-v1"))
        if problem:
            raise WorkflowLoadError(str(problem))
        if in_store and data["id"] != path.stem:
            raise WorkflowLoadError("id: does not match the file name")
        return workflow_from_dict(data, source_path=path, in_store=in_store)

    def load_path(self, path: Path) -> Workflow:
        """Load a workflow file that is not in the store (untrusted for that run, FR-057)."""
        return self._read(path, in_store=False)

    def load(self, id: str) -> Workflow:
        path = self.path(id)
        if not path.is_file():
            raise WorkflowNotFound(f"No workflow has the id {id}.")
        return self._read(path)

    def list(self) -> list[StoredWorkflow]:
        if not self.root.is_dir():
            return []
        stored: list[StoredWorkflow] = []
        for path in sorted(self.root.glob("*.json")):
            try:
                workflow = self._read(path)
            except WorkflowLoadError as error:
                stored.append(StoredWorkflow(path.stem, None, error.problem, None))
            else:
                stored.append(
                    StoredWorkflow(path.stem, workflow, None, workflow.modified)
                )
        return stored

    def save(self, workflow: Workflow) -> str:
        modified = _now()
        saved = replace(
            workflow, modified=modified, created=workflow.created or modified
        )
        data = workflow_to_dict(saved)
        problem = schema.validate(data, schema.load_packaged("workflow-v1"))
        if problem:
            raise ValueError(f"The workflow is not valid: {problem}")
        payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        write_atomic(self.path(workflow.id), payload.encode("utf-8"))
        return modified

    def delete(self, id: str) -> None:
        path = self.path(id)
        if not path.is_file():
            raise WorkflowNotFound(f"No workflow has the id {id}.")
        path.unlink()
        for backup in self.root.glob(f"{id}.json.v*.bak"):
            backup.unlink(missing_ok=True)
        self.runs.delete_all(id)
