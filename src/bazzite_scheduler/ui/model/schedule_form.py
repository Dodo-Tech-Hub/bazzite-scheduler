"""Scheduled workflow form state and autosave eligibility (004 research S17)."""

import locale
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from bazzite_scheduler.engine.model import TriggerSettings
from bazzite_scheduler.host.bridge import HostError
from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.triggers.schedule import (
    Schedule,
    ScheduleKind,
    Weekday,
    calendar_expression,
    check,
    default_schedule,
    dst_gap_note,
    parse_schedule,
    serialize_schedule,
    summary,
)

RANDOM_DELAY_CHOICES = (0, 1, 5, 15, 30, 60)
NOTIFY_ON_FAILURE_LABEL = "Notify me when a run fails"
IF_RUNNING_CHOICES = (
    ("skip", "Skip the new run"),
    ("queue", "Run after the current one"),
)
_FIELDS: dict[ScheduleKind, tuple[str, ...]] = {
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


@dataclass(frozen=True)
class ScheduleFormResult:
    saveable: Schedule | None = None
    error: str | None = None
    summary: str | None = None
    next_times: tuple[datetime, ...] = ()
    notes: tuple[str, ...] = ()
    validity: str | None = None

    def trigger_for_save(
        self, stored: TriggerSettings, *, enable: bool = False
    ) -> TriggerSettings | None:
        if self.saveable is None:
            return None
        return replace(
            stored,
            enabled=bool(stored.enabled or enable),
            notify_on_failure=notify_on_failure_enabled(stored),
            schedule=serialize_schedule(self.saveable),
        )


def notify_on_failure_enabled(trigger: TriggerSettings) -> bool:
    return trigger.notify_on_failure is not False


def form_for_trigger(trigger: TriggerSettings) -> Schedule:
    if trigger.schedule is not None:
        try:
            return parse_schedule(trigger.schedule)
        except ValueError:
            pass
    return default_schedule()


def with_kind(draft: Schedule, kind: ScheduleKind, now: datetime) -> Schedule:
    if kind == draft.kind:
        return draft
    changed = Schedule(
        kind,
        catch_up=draft.catch_up,
        random_delay_minutes=draft.random_delay_minutes,
        if_running=draft.if_running,
    )
    morning = time(8)
    match kind:
        case ScheduleKind.ONCE:
            start = datetime.combine(now.date(), morning, now.tzinfo)
            day = now.date() if start > now else now.date() + timedelta(days=1)
            return replace(changed, date=day, time=morning)
        case ScheduleKind.EVERY_MINUTES | ScheduleKind.EVERY_HOURS:
            return replace(changed, interval=1)
        case ScheduleKind.DAILY:
            return replace(changed, time=morning)
        case ScheduleKind.WEEKLY:
            return replace(changed, time=morning, weekdays=(Weekday.MON,))
        case ScheduleKind.MONTHLY:
            return replace(changed, time=morning, day_of_month=1)
        case ScheduleKind.AFTER_BOOT:
            return replace(changed, delay_minutes=0)
        case ScheduleKind.ADVANCED:
            return replace(changed, expression="")
        case ScheduleKind.AT_LOGIN:
            return changed


def visible_fields(kind: ScheduleKind) -> tuple[str, ...]:
    return _FIELDS[kind]


def option_fields(kind: ScheduleKind) -> tuple[str, ...]:
    match kind:
        case ScheduleKind.AT_LOGIN:
            return ("if_running",)
        case ScheduleKind.AFTER_BOOT:
            return ("random_delay_minutes", "if_running")
        case _:
            return ("catch_up", "random_delay_minutes", "if_running")


def check_draft(
    draft: Schedule, now: datetime, clock_24h: bool, zone: ZoneInfo | None = None
) -> ScheduleFormResult:
    """Validate a draft before autosave. Calendar kinds make one host call."""

    problems = check(draft, now)
    if problems:
        return ScheduleFormResult(error=problems[0])

    advanced = draft.kind == ScheduleKind.ADVANCED
    display = draft
    next_times: tuple[datetime, ...] = ()
    expression = calendar_expression(draft)
    if expression is not None:
        try:
            calendar = systemd.analyze_calendar(expression, 5 if advanced else 3, now)
        except HostError as error:
            return ScheduleFormResult(error=str(error))
        if not calendar.valid:
            message = "This expression is not valid."
            if calendar.reason:
                message = f"{message} {calendar.reason}"
            return ScheduleFormResult(error=message)
        if not calendar.next_times:
            return ScheduleFormResult(error="This schedule never runs again.")
        next_times = calendar.next_times
        if advanced:
            display = replace(draft, expression=calendar.normalized)

    notes: list[str] = []
    if isinstance(draft.day_of_month, int) and draft.day_of_month >= 29:
        notes.append(f"This schedule skips months without day {draft.day_of_month}.")
    if draft.random_delay_minutes and draft.kind != ScheduleKind.AT_LOGIN:
        notes.append(
            f"Starts up to {draft.random_delay_minutes} minutes later than set."
        )
    if zone is not None:
        dst = dst_gap_note(draft, zone, now.date())
        if dst:
            notes.append(dst)

    return ScheduleFormResult(
        saveable=draft,
        summary=summary(display, clock_24h),
        next_times=next_times,
        notes=tuple(notes),
        validity="Valid" if advanced else None,
    )


def locale_clock_24h() -> bool:
    clock_format = locale.nl_langinfo(locale.T_FMT)
    return "%I" not in clock_format and "%r" not in clock_format


def format_run_time(value: datetime, now: datetime, clock_24h: bool) -> str:
    local = value.astimezone(now.tzinfo)
    clock = local.strftime("%H:%M" if clock_24h else "%I:%M %p")
    if not clock_24h:
        clock = clock.lstrip("0")
    days = (local.date() - now.date()).days
    if days == 0:
        return f"today at {clock}"
    if days == 1:
        return f"tomorrow at {clock}"
    if days == -1:
        return f"yesterday at {clock}"
    return f"{local.date().isoformat()} at {clock}"


def next_run_line(
    draft: Schedule, timer: systemd.TimerInfo | None, now: datetime, clock_24h: bool
) -> str | None:
    match draft.kind:
        case ScheduleKind.AT_LOGIN:
            return "At next login"
        case ScheduleKind.AFTER_BOOT:
            return "After the next start"
    if timer is None:
        return None
    if timer.next is not None:
        return f"Next run: {format_run_time(timer.next, now, clock_24h)}"
    if (
        draft.kind == ScheduleKind.ONCE
        and draft.date is not None
        and draft.time is not None
        and datetime.combine(draft.date, draft.time, now.tzinfo) <= now
    ):
        return "Finished"
    return None
