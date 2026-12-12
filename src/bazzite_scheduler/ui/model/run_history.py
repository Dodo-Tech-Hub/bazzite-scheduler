"""Pure view of stored runs for the History tab (004 FR-026, FR-027)."""

from collections.abc import Iterable
from dataclasses import dataclass

from bazzite_scheduler.engine.model import RunRecord, RunResult, Trigger
from bazzite_scheduler.storage.runs import RETENTION
from bazzite_scheduler.ui.model.run_session import format_duration


@dataclass(frozen=True)
class HistoryRow:
    run_id: str
    start: str
    trigger: str
    duration: str
    result: str


def history_rows(records: Iterable[RunRecord]) -> tuple[HistoryRow, ...]:
    return tuple(
        _row(record)
        for record in sorted(
            records, key=lambda item: (item.started, item.run_id), reverse=True
        )[:RETENTION]
    )


def run_trigger_label(record: RunRecord) -> str:
    if record.trigger is Trigger.EVENT and record.event:
        return f"Event: {record.event}"
    return record.trigger.value


def run_result_label(record: RunRecord) -> str:
    result = record.result.value.capitalize() if record.result else "Running"
    if record.result is RunResult.SKIPPED and record.reason is not None:
        result += ": " + record.reason.value.replace("_", " ").capitalize()
    return result


def _row(record: RunRecord) -> HistoryRow:
    duration = "—"
    if record.ended is not None:
        elapsed = record.ended.timestamp() - record.started.timestamp()
        duration = format_duration(max(0, round(elapsed * 1000)))
    return HistoryRow(
        record.run_id,
        f"{record.started:%Y-%m-%d %H:%M:%S}",
        run_trigger_label(record),
        duration,
        run_result_label(record),
    )
