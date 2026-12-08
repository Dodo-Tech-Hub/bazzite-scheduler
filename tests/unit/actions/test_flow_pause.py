"""Pause (spec US5)."""

import threading
import time

import pytest

from bazzite_scheduler.actions import flow
from bazzite_scheduler.actions.flow import PAUSE
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call, run_check

GIVEN = ItemList.of(Kind.TEXT, ["x"])


def test_zero_goes_on_at_once_and_passes_input_on(ctx: FakeRunContext) -> None:
    begun = time.monotonic()
    assert call(PAUSE, ctx, GIVEN, wait=0) == GIVEN
    assert time.monotonic() - begun < 0.5


@pytest.mark.parametrize(
    ("unit", "seconds"), [("seconds", 2), ("minutes", 120), ("hours", 7200)]
)
def test_units_convert_to_seconds(
    ctx: FakeRunContext, monkeypatch: pytest.MonkeyPatch, unit: str, seconds: int
) -> None:
    clock = [0.0]
    monkeypatch.setattr(flow, "monotonic", lambda: clock[0])
    slept: list[float] = []

    def fake_sleep(length: float) -> None:
        slept.append(length)
        clock[0] += length

    monkeypatch.setattr(flow, "sleep", fake_sleep)
    call(PAUSE, ctx, wait=2, unit=unit)
    assert sum(slept) == pytest.approx(seconds)


def test_stop_ends_the_wait_within_a_second(ctx: FakeRunContext) -> None:
    threading.Timer(0.2, ctx.stop.set).start()
    begun = time.monotonic()
    with pytest.raises(ActionError, match="stopped"):
        call(PAUSE, ctx, wait=10, unit="minutes")
    assert time.monotonic() - begun < 1


def test_the_check_warns_when_the_pause_outlasts_the_timeout() -> None:
    assert run_check(PAUSE, wait=59, unit="minutes") == []
    [problem] = run_check(PAUSE, wait=2, unit="hours")
    assert problem.message == "The run will time out before this pause ends."
    assert not problem.blocks_run


def test_wait_has_a_minimum_of_zero() -> None:
    field = next(f for f in PAUSE.settings if f.key == "wait")
    assert field.integer and field.minimum == 0
