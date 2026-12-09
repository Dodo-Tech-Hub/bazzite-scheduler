"""Rows of the start view: sorted, filtered, and described without Gtk (data-model: StartListModel)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from bazzite_scheduler.engine.model import (
    RunRecord,
    RunResult,
    Trust,
    Workflow,
    WorkflowType,
    parse_time,
)
from bazzite_scheduler.storage.workflows import StoredWorkflow

NEWER_VERSION = "Made by a newer version of Bazzite Scheduler"


class StartRowResult(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    STOPPED = "stopped"
    SKIPPED = "skipped"
    NEVER_RUN = "never_run"
    RUNNING = "running"


@dataclass(frozen=True)
class StartRow:
    workflow_id: str
    name: str
    type_title: str
    modified: str
    last_result: StartRowResult
    type_status: str | None
    needs_review: bool
    error: str | None = None
    schedule_enabled: bool | None = None


def _sort_key(row: StartRow) -> float:
    try:
        return parse_time(row.modified).timestamp()
    except ValueError:
        return 0.0


def _result(
    workflow_id: str,
    active: Callable[[str], str | None],
    latest: Callable[[str], RunRecord | None],
) -> StartRowResult:
    if active(workflow_id):
        return StartRowResult.RUNNING
    record = latest(workflow_id)
    if record is None or record.result is None:
        return StartRowResult.NEVER_RUN
    return StartRowResult(RunResult(record.result).value)


class StartListModel:
    """Builds the rows. The type title and the row status come from `ui.types`, so they are injected."""

    def __init__(
        self,
        type_title: Callable[[WorkflowType], str],
        type_status: Callable[[Workflow], str | None] = lambda workflow: None,
    ) -> None:
        self._type_title = type_title
        self._type_status = type_status

    def rows(
        self,
        stored: Sequence[StoredWorkflow],
        active: Callable[[str], str | None],
        latest: Callable[[str], RunRecord | None],
        query: str = "",
    ) -> list[StartRow]:
        """Newest first (FR-003); files that cannot be opened come last; `query` filters by name, ignoring case."""
        good: list[StartRow] = []
        broken: list[StartRow] = []
        needle = query.strip().casefold()
        for item in stored:
            workflow = item.workflow
            if workflow is None:
                error = item.error or "The file cannot be read"
                if "newer version" in error:
                    error = NEWER_VERSION
                row = StartRow(
                    item.id,
                    item.id,
                    "",
                    "",
                    StartRowResult.NEVER_RUN,
                    None,
                    False,
                    error,
                )
                if needle in item.id.casefold():
                    broken.append(row)
                continue
            if needle not in workflow.name.casefold():
                continue
            good.append(
                StartRow(
                    item.id,
                    workflow.name,
                    self._type_title(workflow.type),
                    workflow.modified,
                    _result(item.id, active, latest),
                    self._type_status(workflow),
                    workflow.trust is Trust.UNTRUSTED,
                    schedule_enabled=bool(workflow.trigger.enabled)
                    if workflow.type is WorkflowType.SCHEDULED
                    else None,
                )
            )
        good.sort(key=_sort_key, reverse=True)
        broken.sort(key=lambda r: r.workflow_id)
        return good + broken
