"""Printers for the run command: plain, verbose, and JSON (contracts/cli.md, Output)."""

import json
from typing import Any, TextIO

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import ItemList, RunRecord, RunResult
from bazzite_scheduler.engine.review import ReviewSummary
from bazzite_scheduler.storage.runs import record_to_dict

PROGRAM = "bazzite-scheduler"
COLORS = {
    RunResult.SUCCEEDED: "32",
    RunResult.FAILED: "31",
    RunResult.STOPPED: "33",
    RunResult.SKIPPED: "33",
}


def _items(count: int) -> str:
    return f"{count} item" if count == 1 else f"{count} items"


class PlainPrinter:
    """Final items on stdout, one line per failure on stderr."""

    def __init__(self, stdout: TextIO, stderr: TextIO) -> None:
        self._stdout = stdout
        self._stderr = stderr

    def __call__(self, event: events.Event) -> None:
        if not isinstance(event, events.RunFinished):
            return
        if event.result is RunResult.SUCCEEDED:
            if event.output:
                for value in event.output.values:
                    self._stdout.write(f"{value}\n")
            return
        if event.message:
            self._stderr.write(f"{PROGRAM}: {event.message}\n")


class VerbosePrinter:
    """Progress lines on stderr as the run happens."""

    def __init__(self, stream: TextIO, *, color: bool) -> None:
        self._stream = stream
        self._color = color
        self._names: dict[int, str] = {}
        self._started: Any = None

    def _write(self, text: str) -> None:
        self._stream.write(f"{text}\n")
        self._stream.flush()

    def _name(self, index: int) -> str:
        return self._names.get(index, f"action {index + 1}")

    def _word(self, result: RunResult) -> str:
        if not self._color:
            return result.value
        return f"\x1b[{COLORS[result]}m{result.value}\x1b[0m"

    def __call__(self, event: events.Event) -> None:
        match event:
            case events.RunStarted():
                self._started = event.time
                self._write(
                    f'Run {event.run_id[:4]}… of "{event.workflow_name}" started '
                    f"(trigger: {event.trigger.value})"
                )
            case events.ActionStarted():
                self._names[event.index] = event.name
                self._write(
                    f"[{event.index + 1}] {event.name} started "
                    f"({_items(event.input_count)} in)"
                )
            case events.ConversionApplied():
                self._write(
                    f"[{event.index + 1}] {self._name(event.index)}: "
                    f"converted {event.from_kind.value} to {event.to_kind.value}"
                )
            case events.LogEntry():
                indent = "  " * event.depth
                if event.index is None:
                    self._write(f"{indent}{event.message}")
                else:
                    self._write(
                        f"{indent}[{event.index + 1}] {self._name(event.index)}: {event.message}"
                    )
            case events.ActionFinished():
                self._write(
                    f"[{event.index + 1}] {self._name(event.index)} finished in "
                    f"{event.duration_ms} ms ({_items(len(event.output.values))} out)"
                )
            case events.ActionSkipped():
                self._write(f"[{event.index + 1}] {event.name} skipped (disabled)")
            case events.ActionFailed():
                self._write(
                    f"[{event.index + 1}] {self._name(event.index)} failed after "
                    f"{event.duration_ms} ms: {event.message}"
                )
            case events.Paused():
                self._write(f"Paused before action {event.next_index + 1}")
            case events.RunFinished():
                tail = ""
                if self._started is not None:
                    seconds = (event.ended - self._started).total_seconds()
                    tail = f" in {seconds:.1f} s"
                self._write(f"Run {self._word(event.result)}{tail}")


def json_document(record: RunRecord, output: ItemList | None) -> str:
    """The run record as finally written, plus the final items."""
    data = record_to_dict(record)
    data["output"] = (
        None
        if output is None
        else {"kind": output.kind.value, "values": list(output.values)}
    )
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def format_review(summary: ReviewSummary) -> str:
    """The review summary as plain text for a terminal."""
    lines = ["This workflow will do the following:"]
    for entry in summary.entries:
        notes = [
            n
            for n, on in (
                ("runs on the host", entry.runs_on_host),
                ("needs a person", entry.needs_person),
            )
            if on
        ]
        suffix = f" ({', '.join(notes)})" if notes else ""
        lines.append(f"  {entry.index + 1}. {entry.name}{suffix}")
        for touch in entry.touches:
            operation = (
                f" [{touch.operation.value.replace('_', ' ')}]"
                if touch.operation
                else ""
            )
            warning = " !! deletes permanently" if touch.permanent else ""
            lines.append(f"       {touch.label}: {touch.value}{operation}{warning}")
        if entry.input_touch and entry.input_touch.operation:
            lines.append(
                f"       Input items: {entry.input_touch.operation.value.replace('_', ' ')}"
            )
    lines.append(f"Trigger: {summary.trigger_line}")
    return "\n".join(lines) + "\n"
