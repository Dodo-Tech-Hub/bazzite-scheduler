"""Run records: one JSON file per run, written at start and completed at the end (FR-042 to FR-045)."""

import json
import shutil
from dataclasses import replace
from datetime import UTC
from pathlib import Path
from typing import Any

from bazzite_scheduler.engine.model import (
    ActionLog,
    ActionOutcome,
    ItemList,
    Kind,
    LogEntry,
    LogLevel,
    Reason,
    RunRecord,
    RunResult,
    Trigger,
    format_time,
    is_uuid,
    parse_time,
)
from bazzite_scheduler.storage import schema
from bazzite_scheduler.storage.active import active_run
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.paths import state_home

RETENTION = 100
NEEDS_REASON = {RunResult.FAILED, RunResult.SKIPPED}


def record_to_dict(record: RunRecord) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "run_id": record.run_id,
        "workflow_id": record.workflow_id,
        "workflow_name": record.workflow_name,
        "trigger": record.trigger.value,
        "event": record.event,
        "started": format_time(record.started),
        "ended": format_time(record.ended) if record.ended else None,
        "result": record.result.value if record.result else None,
        "reason": record.reason.value if record.reason else None,
        "message": record.message,
        "timeout_seconds": record.timeout_seconds,
        "input": {"kind": record.input.kind.value, "values": list(record.input.values)},
        "actions": [_action_to_dict(a) for a in record.actions],
        "log": [
            {
                "time": format_time(e.time),
                "action_index": e.action_index,
                "depth": e.depth,
                "level": e.level.value,
                "message": e.message,
            }
            for e in record.log
        ],
    }


def _action_to_dict(action: ActionLog) -> dict[str, Any]:
    return {
        "index": action.index,
        "action_id": action.action_id,
        "definition": action.definition,
        "name": action.name,
        "outcome": action.outcome.value,
        "started": format_time(action.started) if action.started else None,
        "ended": format_time(action.ended) if action.ended else None,
        "duration_ms": action.duration_ms,
        "input_count": action.input_count,
        "output_count": action.output_count,
        "conversion": (
            {"from": action.conversion[0].value, "to": action.conversion[1].value}
            if action.conversion
            else None
        ),
        "message": action.message,
    }


def record_from_dict(data: dict[str, Any]) -> RunRecord:
    return RunRecord(
        run_id=data["run_id"],
        workflow_id=data["workflow_id"],
        workflow_name=data["workflow_name"],
        trigger=Trigger(data["trigger"]),
        event=data.get("event"),
        started=parse_time(data["started"]),
        ended=parse_time(data["ended"]) if data["ended"] else None,
        result=RunResult(data["result"]) if data["result"] else None,
        reason=Reason(data["reason"]) if data["reason"] else None,
        message=data["message"],
        timeout_seconds=data["timeout_seconds"],
        input=ItemList.of(Kind(data["input"]["kind"]), data["input"]["values"]),
        actions=tuple(_action_from_dict(a) for a in data["actions"]),
        log=tuple(
            LogEntry(
                time=parse_time(e["time"]),
                action_index=e["action_index"],
                depth=e["depth"],
                level=LogLevel(e["level"]),
                message=e["message"],
            )
            for e in data["log"]
        ),
    )


def _action_from_dict(data: dict[str, Any]) -> ActionLog:
    conversion = data["conversion"]
    return ActionLog(
        index=data["index"],
        action_id=data["action_id"],
        definition=data["definition"],
        name=data["name"],
        outcome=ActionOutcome(data["outcome"]),
        started=parse_time(data["started"]) if data["started"] else None,
        ended=parse_time(data["ended"]) if data["ended"] else None,
        duration_ms=data["duration_ms"],
        input_count=data["input_count"],
        output_count=data["output_count"],
        conversion=(Kind(conversion["from"]), Kind(conversion["to"]))
        if conversion
        else None,
        message=data["message"],
    )


def _interrupted(record: RunRecord) -> RunRecord:
    last = record.log[-1].time if record.log else record.started
    return replace(
        record,
        ended=last,
        result=RunResult.FAILED,
        reason=Reason.INTERRUPTED,
        message="The run was interrupted before it finished.",
    )


def _file_name(record: RunRecord) -> str:
    utc = record.started.astimezone(UTC)
    stamp = f"{utc:%Y%m%dT%H%M%S}{utc.microsecond // 1000:03d}Z"
    return f"{stamp}-{record.run_id}.json"


class RunRecordStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root if root is not None else state_home() / "runs"

    def _folder(self, workflow_id: str) -> Path:
        if not is_uuid(workflow_id):
            raise ValueError(f"Not a workflow id: {workflow_id!r}")
        return self.root / workflow_id

    def _write(self, record: RunRecord) -> Path:
        if record.result in NEEDS_REASON and record.reason is None:
            raise ValueError("A failed or skipped run record needs a reason.")
        data = record_to_dict(record)
        problem = schema.validate(data, schema.load_packaged("run-record-v1"))
        if problem:
            raise ValueError(f"The run record is not valid: {problem}")
        path = self._folder(record.workflow_id) / _file_name(record)
        payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        write_atomic(path, payload.encode("utf-8"))
        return path

    def create(self, record: RunRecord) -> None:
        self._write(record)

    def finish(self, record: RunRecord) -> None:
        path = self._write(record)
        for stale in self._files(path.parent)[RETENTION:]:
            stale.unlink(missing_ok=True)

    @staticmethod
    def _files(folder: Path) -> list[Path]:
        if not folder.is_dir():
            return []
        return sorted(folder.glob("*.json"), key=lambda p: p.name, reverse=True)

    @staticmethod
    def _read(path: Path) -> RunRecord | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if schema.validate(data, schema.load_packaged("run-record-v1")):
                return None
            return record_from_dict(data)
        except OSError, ValueError, KeyError:
            return None  # ponytail: unreadable records are skipped silently, show them in the log view if people need it.

    def list(self, workflow_id: str) -> list[RunRecord]:
        """Newest first; an unfinished record whose run does not hold the lock reads as interrupted."""
        records: list[RunRecord] = []
        holder: str | None = None
        looked = False
        for path in self._files(self._folder(workflow_id)):
            record = self._read(path)
            if record is None:
                continue
            if record.result is None:
                if not looked:
                    holder, looked = active_run(workflow_id), True
                if holder != record.run_id:
                    record = _interrupted(record)
            records.append(record)
        return records

    def finalize_interrupted(self, workflow_id: str, *, keep: str) -> None:
        """Rewrite every unfinished record except run `keep`; call only while holding the lock."""
        for path in self._files(self._folder(workflow_id)):
            record = self._read(path)
            if record is not None and record.result is None and record.run_id != keep:
                self._write(_interrupted(record))

    def latest(self, workflow_id: str) -> RunRecord | None:
        records = self.list(workflow_id)
        return records[0] if records else None

    def delete_all(self, workflow_id: str) -> None:
        shutil.rmtree(self._folder(workflow_id), ignore_errors=True)
