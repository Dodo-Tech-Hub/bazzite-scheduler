from datetime import datetime

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel, RunResult
from bazzite_scheduler.engine.redact import HIDDEN, Redactor
from tests.unit.builders import START

NOW: datetime = START


def test_values_become_hidden() -> None:
    redactor = Redactor(["s3cr3t"])
    assert redactor.apply("use s3cr3t here s3cr3t") == f"use {HIDDEN} here {HIDDEN}"
    assert HIDDEN == "[hidden]"


def test_an_empty_secret_is_never_masked() -> None:
    redactor = Redactor([""])
    redactor.add("")
    assert redactor.apply("abc") == "abc"


def test_the_longest_value_goes_first() -> None:
    redactor = Redactor(["pass", "password1"])
    assert redactor.apply("password1") == HIDDEN


def test_values_added_later_apply_from_then_on() -> None:
    redactor = Redactor([])
    assert redactor.apply("tok") == "tok"
    redactor.add("tok")
    assert redactor.apply("tok") == HIDDEN


def test_items_are_redacted() -> None:
    redactor = Redactor(["x1"])
    items = ItemList.of(Kind.TEXT, ["a x1", "b"])
    assert redactor.apply_items(items) == ItemList.of(Kind.TEXT, [f"a {HIDDEN}", "b"])


def test_event_text_is_redacted_except_the_final_output() -> None:
    redactor = Redactor(["s3"])
    output = ItemList.of(Kind.TEXT, ["s3"])
    log = events.redact_event(
        events.LogEntry("r", NOW, 0, 0, LogLevel.INFO, "has s3"), redactor
    )
    assert isinstance(log, events.LogEntry)
    assert log.message == f"has {HIDDEN}"
    finished = events.redact_event(
        events.ActionFinished("r", NOW, 0, 1, output), redactor
    )
    assert isinstance(finished, events.ActionFinished)
    assert finished.output.values == (HIDDEN,)
    failed = events.redact_event(
        events.ActionFailed("r", NOW, 0, 1, "bad s3"), redactor
    )
    assert isinstance(failed, events.ActionFailed)
    assert failed.message == f"bad {HIDDEN}"
    done = events.redact_event(
        events.RunFinished("r", NOW, RunResult.SUCCEEDED, None, "m s3", NOW, output),
        redactor,
    )
    assert isinstance(done, events.RunFinished)
    assert done.message == f"m {HIDDEN}"
    assert done.output == output
    shown = events.redact_event(
        events.ShowWhenRun("r", NOW, 0, {"key": "s3", "n": 3}, ()), redactor
    )
    assert isinstance(shown, events.ShowWhenRun)
    assert shown.settings == {"key": HIDDEN, "n": 3}
