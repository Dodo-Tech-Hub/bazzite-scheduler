"""Editable schedule values, local checks and systemd calendar expressions (004 data-model, research S2)."""

import re
from calendar import monthrange
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Any, Literal
from zoneinfo import ZoneInfo

from bazzite_scheduler.engine.checks import Issue, IssueCode
from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage.schema import load_packaged, validate


class ScheduleKind(StrEnum):
    ONCE = "once"
    EVERY_MINUTES = "every_minutes"
    EVERY_HOURS = "every_hours"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    AT_LOGIN = "at_login"
    AFTER_BOOT = "after_boot"
    ADVANCED = "advanced"


class Weekday(StrEnum):
    MON = "mon"
    TUE = "tue"
    WED = "wed"
    THU = "thu"
    FRI = "fri"
    SAT = "sat"
    SUN = "sun"


@dataclass(frozen=True)
class Schedule:
    """Kind-specific fields and the three shared run options in trigger.schedule."""

    kind: ScheduleKind
    date: date | None = None
    time: time | None = None
    interval: int | None = None
    weekdays: tuple[Weekday, ...] = ()
    day_of_month: int | Literal["last"] | None = None
    delay_minutes: int | None = None
    expression: str | None = None
    catch_up: bool = True
    random_delay_minutes: int = 0
    if_running: Literal["skip", "queue"] = "skip"


_KIND_FIELDS: dict[ScheduleKind, tuple[str, ...]] = {
    ScheduleKind.ONCE: ("date", "time"),
    ScheduleKind.EVERY_MINUTES: ("interval",),
    ScheduleKind.EVERY_HOURS: ("interval",),
    ScheduleKind.DAILY: ("time",),
    ScheduleKind.WEEKLY: ("weekdays", "time"),
    ScheduleKind.MONTHLY: ("day_of_month", "time"),
    ScheduleKind.AT_LOGIN: (),
    ScheduleKind.AFTER_BOOT: ("delay_minutes",),
    ScheduleKind.ADVANCED: ("expression",),
}
_OPTION_FIELDS = {"kind", "catch_up", "random_delay_minutes", "if_running"}
_MINUTES = (1, 2, 5, 10, 15, 20, 30)
_HOURS = (1, 2, 3, 4, 6, 8, 12)
_RANDOM_DELAY = (0, 1, 5, 15, 30, 60)
_EXPRESSION = re.compile(r"[A-Za-z0-9 ,.:*/~+_-]{1,200}")


def default_schedule() -> Schedule:
    return Schedule(ScheduleKind.DAILY, time=time(8))


def stored_schedule(workflow: Workflow) -> Schedule:
    trigger = workflow.trigger
    if (
        trigger.schedule is None
        or trigger.enabled is None
        or trigger.notify_on_failure is None
    ):
        raise ValueError("Set up this workflow's schedule.")
    schedule = parse_schedule(trigger.schedule)
    # The editor checks the date at save time. Its Once schedule later becomes Finished.
    problems = check(schedule, datetime.min)
    if problems:
        raise ValueError(problems[0])
    return schedule


def check_workflow(workflow: Workflow) -> list[Issue]:
    trigger = workflow.trigger
    try:
        stored_schedule(workflow)
    except ValueError as error:
        code = (
            IssueCode.MISSING_SCHEDULE
            if trigger.schedule is None
            or trigger.enabled is None
            or trigger.notify_on_failure is None
            else IssueCode.BAD_SCHEDULE
        )
        return [Issue(code, str(error))]
    return []


def review_line(workflow: Workflow) -> str:
    from bazzite_scheduler.triggers.event_model import (
        conditions_review_line,
        parse_options,
    )

    try:
        schedule = stored_schedule(workflow)
    except ValueError:
        return "Schedule needs setup."
    schedule_line = summary(schedule, clock_24h=True) or "Runs on a custom schedule."
    conditions = conditions_review_line(parse_options(workflow.trigger.extra))
    return "\n".join(filter(None, (schedule_line, conditions)))


def _unused(kind: ScheduleKind, raw: Mapping[str, object]) -> list[str]:
    return [
        f'The {kind.value} schedule does not use "{name}".'
        for name in sorted(raw.keys() - _OPTION_FIELDS - set(_KIND_FIELDS[kind]))
    ]


def parse_schedule(raw: Mapping[str, Any]) -> Schedule:
    """Read trigger.schedule. The file schema checks structural types; check() validates an editable schedule."""

    schema = load_packaged("workflow-v1")["$defs"]["schedule"]
    problem = validate(dict(raw), schema)
    if problem:
        raise ValueError(str(problem))
    kind = ScheduleKind(raw["kind"])
    unused = _unused(kind, raw)
    if unused:
        raise ValueError(unused[0])
    for name in ("interval", "random_delay_minutes", "delay_minutes", "day_of_month"):
        if (
            name in raw
            and not (name == "day_of_month" and raw[name] == "last")
            and type(raw[name]) is not int
        ):
            raise ValueError(f"{name} must be a whole number.")
    days = [Weekday(value) for value in raw.get("weekdays", ())]
    return Schedule(
        kind,
        date=date.fromisoformat(raw["date"]) if "date" in raw else None,
        time=time.fromisoformat(raw["time"]) if "time" in raw else None,
        interval=raw.get("interval"),
        weekdays=tuple(sorted(days, key=list(Weekday).index)),
        day_of_month=raw.get("day_of_month"),
        delay_minutes=raw.get("delay_minutes"),
        expression=raw.get("expression"),
        catch_up=raw["catch_up"],
        random_delay_minutes=raw["random_delay_minutes"],
        if_running=raw["if_running"],
    )


def serialize_schedule(schedule: Schedule) -> dict[str, Any]:
    """Return the JSON object stored under trigger.schedule, preserving editable values."""

    raw: dict[str, Any] = {
        "kind": schedule.kind.value,
        "catch_up": schedule.catch_up,
        "random_delay_minutes": schedule.random_delay_minutes,
        "if_running": schedule.if_running,
    }
    if schedule.date is not None:
        raw["date"] = schedule.date.isoformat()
    if schedule.time is not None:
        raw["time"] = schedule.time.isoformat(timespec="minutes")
    if schedule.weekdays or schedule.kind == ScheduleKind.WEEKLY:
        raw["weekdays"] = [
            day.value for day in sorted(schedule.weekdays, key=list(Weekday).index)
        ]
    for name in ("interval", "day_of_month", "delay_minutes", "expression"):
        value = getattr(schedule, name)
        if value is not None:
            raw[name] = value
    return raw


def check(schedule: Schedule, now: datetime) -> list[str]:
    """Return local save-time problems. Supply now in the schedule's local time zone."""

    raw = serialize_schedule(schedule)
    problems = _unused(schedule.kind, raw)
    fields = _KIND_FIELDS[schedule.kind]
    if "time" in fields:
        if schedule.time is None:
            problems.append("Pick a time.")
        elif (
            schedule.time.tzinfo is not None
            or schedule.time.second
            or schedule.time.microsecond
        ):
            problems.append("Pick a local time in hours and minutes.")
    if schedule.kind == ScheduleKind.ONCE:
        if schedule.date is None:
            problems.append("Pick a date.")
        elif (
            schedule.time is not None
            and datetime.combine(schedule.date, schedule.time, now.tzinfo) <= now
        ):
            problems.append("Pick a time in the future.")
    if (
        schedule.kind == ScheduleKind.EVERY_MINUTES
        and schedule.interval not in _MINUTES
    ):
        problems.append("Pick a minute interval of 1, 2, 5, 10, 15, 20 or 30.")
    if schedule.kind == ScheduleKind.EVERY_HOURS and schedule.interval not in _HOURS:
        problems.append("Pick an hour interval of 1, 2, 3, 4, 6, 8 or 12.")
    if schedule.kind == ScheduleKind.WEEKLY:
        if not schedule.weekdays:
            problems.append("Pick at least one day.")
        elif len(set(schedule.weekdays)) != len(schedule.weekdays):
            problems.append("Pick each weekday only once.")
    if (
        schedule.kind == ScheduleKind.MONTHLY
        and schedule.day_of_month != "last"
        and not (
            isinstance(schedule.day_of_month, int) and 1 <= schedule.day_of_month <= 31
        )
    ):
        problems.append("Pick a day from 1 to 31 or the last day of the month.")
    if schedule.kind == ScheduleKind.AFTER_BOOT and (
        schedule.delay_minutes is None or not 0 <= schedule.delay_minutes <= 60
    ):
        problems.append("Pick a delay from 0 to 60 minutes.")
    if schedule.kind == ScheduleKind.ADVANCED and not _EXPRESSION.fullmatch(
        schedule.expression or ""
    ):
        problems.append(
            "This expression is not valid. Use 1 to 200 letters, digits, spaces or calendar punctuation."
        )
    if schedule.random_delay_minutes not in _RANDOM_DELAY:
        problems.append("Pick a random delay of 0, 1, 5, 15, 30 or 60 minutes.")
    return problems


def calendar_expression(schedule: Schedule) -> str | None:
    """Build the expression for systemd-analyze. Unit rendering uses the normalized result of that call."""

    match schedule.kind:
        case ScheduleKind.AFTER_BOOT | ScheduleKind.AT_LOGIN:
            return None
        case ScheduleKind.ADVANCED:
            if not _EXPRESSION.fullmatch(schedule.expression or ""):
                raise ValueError("This expression is not valid.")
            return schedule.expression
        case ScheduleKind.EVERY_MINUTES:
            if schedule.interval not in _MINUTES:
                raise ValueError("Pick a valid minute interval.")
            return f"*-*-* *:00/{schedule.interval}:00"
        case ScheduleKind.EVERY_HOURS:
            if schedule.interval not in _HOURS:
                raise ValueError("Pick a valid hour interval.")
            return f"*-*-* 00/{schedule.interval}:00:00"
    if schedule.time is None:
        raise ValueError("Pick a time.")
    clock = schedule.time.strftime("%H:%M:00")
    match schedule.kind:
        case ScheduleKind.DAILY:
            return f"*-*-* {clock}"
        case ScheduleKind.ONCE:
            if schedule.date is None:
                raise ValueError("Pick a date.")
            return f"{schedule.date.isoformat()} {clock}"
        case ScheduleKind.WEEKLY:
            days = ",".join(
                day.value.title() for day in Weekday if day in schedule.weekdays
            )
            if not days:
                raise ValueError("Pick at least one day.")
            return f"{days} *-*-* {clock}"
        case ScheduleKind.MONTHLY:
            if schedule.day_of_month == "last":
                return f"*-*~01 {clock}"
            if schedule.day_of_month is None or not 1 <= schedule.day_of_month <= 31:
                raise ValueError(
                    "Pick a day from 1 to 31 or the last day of the month."
                )
            return f"*-*-{schedule.day_of_month:02d} {clock}"


_DAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
_DAY_LABEL = r"Mon|Tue|Wed|Thu|Fri|Sat|Sun"
_ADVANCED_DAYS = rf"(?:{_DAY_LABEL})(?:\.\.(?:{_DAY_LABEL}))?"
_ADVANCED_TIME = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:00"
_ADVANCED_SUMMARY = re.compile(
    rf"(?:(?P<days>{_ADVANCED_DAYS}(?:,{_ADVANCED_DAYS})*) )?"
    rf"\*-\*-\* (?P<times>{_ADVANCED_TIME}(?:,{_ADVANCED_TIME})*)"
)
_DST_NOTE = "On the day the clocks go forward, this time does not exist and that run is skipped."


def display_time(value: time, clock_24h: bool) -> str:
    if clock_24h:
        return value.isoformat(timespec="minutes")
    period = "AM" if value.hour < 12 else "PM"
    return f"{value.hour % 12 or 12}:{value.minute:02d} {period}"


def _join_parts(parts: Sequence[str]) -> str:
    if len(parts) == 1:
        return parts[0]
    return f"{', '.join(parts[:-1])} and {parts[-1]}"


def display_weekdays(days: Sequence[Weekday]) -> str:
    names = [name for day, name in zip(Weekday, _DAY_NAMES, strict=True) if day in days]
    return _join_parts(names) if names else ""


def _weekday_summary(indices: set[int], clock: str) -> str:
    if indices == set(range(7)):
        return f"Every day at {clock}"
    if indices == set(range(5)):
        return f"Every weekday at {clock}"
    days = [day for index, day in enumerate(Weekday) if index in indices]
    return f"Every {display_weekdays(days)} at {clock}"


def _advanced_summary(expression: str | None, clock_24h: bool) -> str | None:
    # The caller supplies Schedule.expression in the normalized form from systemd (004 data-model and research S4).
    match = _ADVANCED_SUMMARY.fullmatch(expression or "")
    if match is None:
        return None
    times = [
        display_time(time.fromisoformat(value), clock_24h)
        for value in match["times"].split(",")
    ]
    clock = _join_parts(times)
    if match["days"] is None:
        return f"Every day at {clock}"

    labels = {day.value.title(): index for index, day in enumerate(Weekday)}
    indices: set[int] = set()
    for item in match["days"].split(","):
        first, _, last = item.partition("..")
        start, end = labels[first], labels[last or first]
        if start > end:
            return None
        indices.update(range(start, end + 1))
    return _weekday_summary(indices, clock)


def summary(schedule: Schedule, clock_24h: bool) -> str | None:
    """Describe a schedule in plain English when its display fields are available."""

    match schedule.kind:
        case ScheduleKind.ADVANCED:
            return _advanced_summary(schedule.expression, clock_24h)
        case ScheduleKind.AT_LOGIN:
            return "When you log in"
        case ScheduleKind.AFTER_BOOT:
            if schedule.delay_minutes is None:
                return None
            if schedule.delay_minutes == 0:
                return "When the computer starts"
            return f"{schedule.delay_minutes} minutes after the computer starts"
        case ScheduleKind.EVERY_MINUTES | ScheduleKind.EVERY_HOURS:
            if schedule.interval is None:
                return None
            unit = "minute" if schedule.kind == ScheduleKind.EVERY_MINUTES else "hour"
            return (
                f"Every {unit}"
                if schedule.interval == 1
                else f"Every {schedule.interval} {unit}s"
            )

    if schedule.time is None:
        return None
    clock = display_time(schedule.time, clock_24h)
    match schedule.kind:
        case ScheduleKind.ONCE if schedule.date is not None:
            return f"Once on {schedule.date.isoformat()} at {clock}"
        case ScheduleKind.DAILY:
            return f"Every day at {clock}"
        case ScheduleKind.WEEKLY if schedule.weekdays:
            days = {
                index for index, day in enumerate(Weekday) if day in schedule.weekdays
            }
            return _weekday_summary(days, clock)
        case ScheduleKind.MONTHLY if schedule.day_of_month is not None:
            day_name = (
                "the last day"
                if schedule.day_of_month == "last"
                else f"day {schedule.day_of_month}"
            )
            return f"Every month on {day_name} at {clock}"
    return None


def dst_gap_note(schedule: Schedule, zone: ZoneInfo, today: date) -> str | None:
    """Warn if a run falls in a local clock gap within the next 12 months."""

    if schedule.time is None or schedule.kind not in (
        ScheduleKind.DAILY,
        ScheduleKind.WEEKLY,
        ScheduleKind.MONTHLY,
    ):
        return None
    year = today.year + 1
    end = today.replace(year=year, day=min(today.day, monthrange(year, today.month)[1]))
    weekdays = {index for index, day in enumerate(Weekday) if day in schedule.weekdays}
    for offset in range((end - today).days):
        day = today + timedelta(days=offset)
        if schedule.kind == ScheduleKind.WEEKLY and day.weekday() not in weekdays:
            continue
        if schedule.kind == ScheduleKind.MONTHLY:
            month_day = schedule.day_of_month
            if month_day == "last":
                month_day = monthrange(day.year, day.month)[1]
            if day.day != month_day:
                continue
        local = datetime.combine(day, schedule.time, zone)
        if local.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != local.replace(
            tzinfo=None
        ):
            return _DST_NOTE
    return None
