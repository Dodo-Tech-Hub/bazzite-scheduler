from dataclasses import replace
from datetime import date, time
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import TriggerSettings, Workflow, WorkflowType
from bazzite_scheduler.triggers.schedule import (
    Schedule,
    ScheduleKind,
    Weekday,
    serialize_schedule,
)
from bazzite_scheduler.triggers.units import render
from tests.unit.triggers.test_unit_names import ID, PREFIX

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "units"


def workflow(schedule: Schedule) -> Workflow:
    return Workflow(
        ID,
        "Test workflow",
        type=WorkflowType.SCHEDULED,
        trigger=TriggerSettings(schedule=serialize_schedule(schedule)),
    )


@pytest.mark.parametrize(
    ("schedule", "calendar"),
    [
        (
            Schedule(ScheduleKind.ONCE, date=date(2026, 12, 24), time=time(8)),
            "2026-12-24 08:00:00",
        ),
        (Schedule(ScheduleKind.EVERY_MINUTES, interval=15), "*-*-* *:00/15:00"),
        (Schedule(ScheduleKind.EVERY_HOURS, interval=6), "*-*-* 00/6:00:00"),
        (
            Schedule(
                ScheduleKind.DAILY, time=time(8), catch_up=False, random_delay_minutes=5
            ),
            "*-*-* 08:00:00",
        ),
        (
            Schedule(
                ScheduleKind.WEEKLY,
                time=time(18, 30),
                weekdays=(Weekday.MON, Weekday.FRI),
            ),
            "Mon,Fri *-*-* 18:30:00",
        ),
        (
            Schedule(ScheduleKind.MONTHLY, time=time(8), day_of_month="last"),
            "*-*~01 08:00:00",
        ),
        (
            Schedule(ScheduleKind.ADVANCED, expression="Mon..Fri 08:00"),
            "Mon..Fri *-*-* 08:00:00",
        ),
        (Schedule(ScheduleKind.AT_LOGIN), None),
        (
            Schedule(ScheduleKind.AFTER_BOOT, delay_minutes=5, random_delay_minutes=15),
            None,
        ),
    ],
)
def test_golden_units(schedule: Schedule, calendar: str | None) -> None:
    kind = schedule.kind.value
    service = kind if schedule.kind == ScheduleKind.AT_LOGIN else "schedule"
    expected = {f"{PREFIX}.service": (FIXTURES / f"{service}.service").read_text()}
    if schedule.kind != ScheduleKind.AT_LOGIN:
        expected[f"{PREFIX}.timer"] = (FIXTURES / f"{kind}.timer").read_text()
    assert render(workflow(schedule), calendar) == expected


def test_description_and_zero_boot_delay() -> None:
    wf = replace(
        workflow(Schedule(ScheduleKind.AFTER_BOOT, delay_minutes=0)),
        name='50% \\\n"Test"\r\x00',
    )
    timer = render(wf, None)[f"{PREFIX}.timer"]
    assert 'Description=Bazzite Scheduler: 50%% "Test"\n' in timer
    assert "\nOnBootSec=1s\n" in timer


@pytest.mark.parametrize("bad_id", ["not-a-uuid", f"{ID}\n"])
def test_reject_invalid_id(bad_id: str) -> None:
    with pytest.raises(ValueError):
        render(replace(workflow(Schedule(ScheduleKind.AT_LOGIN)), id=bad_id), None)


def test_reject_injected_calendar_directive() -> None:
    with pytest.raises(ValueError):
        render(
            workflow(Schedule(ScheduleKind.DAILY, time=time(8))),
            "*-*-* 08:00:00\n[Unit]",
        )
