import io
import json
from datetime import timedelta

from bazzite_scheduler.cli.output import PlainPrinter, VerbosePrinter, json_document
from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import (
    ItemList,
    Kind,
    LogLevel,
    Reason,
    RunResult,
    Trigger,
)
from tests.unit.builders import START, make_record, new_id

RUN_ID = "3f2b0000-0000-4000-8000-000000000000"


def finished(
    result: RunResult,
    reason: Reason | None = None,
    message: str | None = None,
    output: ItemList | None = None,
    seconds: float = 0.1,
) -> events.RunFinished:
    return events.RunFinished(
        RUN_ID,
        START + timedelta(seconds=seconds),
        result,
        reason,
        message,
        START + timedelta(seconds=seconds),
        output,
    )


def test_plain_prints_final_items_one_per_line() -> None:
    out, err = io.StringIO(), io.StringIO()
    printer = PlainPrinter(out, err)
    printer(finished(RunResult.SUCCEEDED, output=ItemList.of(Kind.TEXT, ["a", "b c"])))
    assert out.getvalue() == "a\nb c\n"
    assert err.getvalue() == ""


def test_plain_prints_one_line_errors_to_stderr() -> None:
    out, err = io.StringIO(), io.StringIO()
    printer = PlainPrinter(out, err)
    printer(
        finished(
            RunResult.FAILED,
            Reason.ACTION_FAILED,
            'Action 2 "Run Test Command" failed: The program exited with status 1.',
        )
    )
    assert out.getvalue() == ""
    assert err.getvalue() == (
        'bazzite-scheduler: Action 2 "Run Test Command" failed: '
        "The program exited with status 1.\n"
    )


def test_plain_ignores_other_events() -> None:
    out, err = io.StringIO(), io.StringIO()
    PlainPrinter(out, err)(events.ActionSkipped(RUN_ID, START, 0, "X"))
    assert out.getvalue() == err.getvalue() == ""


def feed(printer: VerbosePrinter) -> None:
    printer(events.RunStarted(RUN_ID, START, "w", "Say hello", Trigger.COMMAND_LINE, 3))
    printer(events.ActionStarted(RUN_ID, START, 0, "a1", "Emit Text", 0))
    printer(events.LogEntry(RUN_ID, START, 0, 0, LogLevel.INFO, "hello"))
    printer(
        events.ActionFinished(RUN_ID, START, 0, 12, ItemList.of(Kind.TEXT, ["a", "b"]))
    )
    printer(events.ActionStarted(RUN_ID, START, 1, "a2", "Copy Files", 2))
    printer(events.ConversionApplied(RUN_ID, START, 1, Kind.TEXT, Kind.FILE))
    printer(events.ActionFailed(RUN_ID, START, 1, 40, "It broke."))
    printer(events.ActionSkipped(RUN_ID, START, 2, "Third"))
    printer(events.Paused(RUN_ID, START, 2))
    printer(finished(RunResult.FAILED, Reason.ACTION_FAILED, "x", seconds=0.1))


def test_verbose_progress_lines() -> None:
    err = io.StringIO()
    feed(VerbosePrinter(err, color=False))
    assert err.getvalue().splitlines() == [
        'Run 3f2b… of "Say hello" started (trigger: Command line)',
        "[1] Emit Text started (0 items in)",
        "[1] Emit Text: hello",
        "[1] Emit Text finished in 12 ms (2 items out)",
        "[2] Copy Files started (2 items in)",
        "[2] Copy Files: converted text to file",
        "[2] Copy Files failed after 40 ms: It broke.",
        "[3] Third skipped (disabled)",
        "Paused before action 3",
        "Run failed in 0.1 s",
    ]


def test_verbose_colors_only_the_result_word() -> None:
    err = io.StringIO()
    printer = VerbosePrinter(err, color=True)
    printer(events.RunStarted(RUN_ID, START, "w", "N", Trigger.COMMAND_LINE, 0))
    printer(finished(RunResult.SUCCEEDED))
    last = err.getvalue().splitlines()[-1]
    assert last.startswith("Run \x1b[")
    assert "succeeded\x1b[0m in 0.1 s" in last


def test_verbose_singular_item() -> None:
    err = io.StringIO()
    printer = VerbosePrinter(err, color=False)
    printer(events.ActionStarted(RUN_ID, START, 0, "a", "X", 1))
    assert err.getvalue() == "[1] X started (1 item in)\n"


def test_json_document_is_the_record_plus_output() -> None:
    record = make_record(
        new_id(), ended=START, result=RunResult.SUCCEEDED, message=None
    )
    text = json_document(record, ItemList.of(Kind.TEXT, ["a"]))
    assert text.endswith("\n")
    data = json.loads(text)
    assert data["run_id"] == record.run_id
    assert data["result"] == "succeeded"
    assert data["output"] == {"kind": "text", "values": ["a"]}
    assert json.loads(json_document(record, None))["output"] is None
