"""Start and finish hooks for Schedule runs (004 research S7, S10 and S15)."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from bazzite_scheduler.engine.events import Event, RunStarted
from bazzite_scheduler.engine.hooks import (
    RUN,
    WAIT_AND_RUN,
    Quiet,
    Skip,
    StartDecision,
)
from bazzite_scheduler.engine.launch import StopResult, active_run, stop_run
from bazzite_scheduler.engine.model import (
    ItemList,
    Reason,
    RunResult,
    Trigger,
    Workflow,
    WorkflowType,
)
from bazzite_scheduler.engine.runner import desktop_available
from bazzite_scheduler.host.bridge import HostError
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.schedule_state import ScheduleState, ScheduleStateStore
from bazzite_scheduler.storage.unit_files import UnitFileStore
from bazzite_scheduler.triggers import automatic, systemd, units
from bazzite_scheduler.triggers.failure_notice import send_run_failed
from bazzite_scheduler.triggers.schedule import (
    Schedule,
    ScheduleKind,
    calendar_expression,
    parse_schedule,
)

if TYPE_CHECKING:
    from bazzite_scheduler.engine.launch import RunOutcome


def current_boot_id() -> str | None:
    try:
        return (
            Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
            or None
        )
    except OSError:
        return None


def _next(expression: str, base: datetime) -> datetime | None:
    result = systemd.analyze_calendar(expression, 1, base)
    if not result.valid:
        raise ValueError(result.reason or "The schedule is invalid.")
    return result.next_times[0] if result.next_times else None


def stop_with_schedule_fallback(workflow_id: str) -> StopResult:
    """Stop by run ID first. Use systemd as a fallback for an owned Schedule service."""
    result = stop_run(workflow_id)
    if result is not StopResult.STILL_RUNNING:
        return result
    try:
        record = RunRecordStore().latest(workflow_id)
        if (
            record is None
            or record.trigger is not Trigger.SCHEDULE
            or record.run_id != active_run(workflow_id)
        ):
            return result
        service, *_ = units.unit_names(workflow_id, ScheduleKind.AT_LOGIN)
        if UnitFileStore().read(service) is None:
            return result
        systemd.stop_service(service)
        if active_run(workflow_id) is None:
            return StopResult.STOPPED
    except HostError, OSError:
        pass
    return result


class ScheduleRunHooks:
    def __init__(self, *, can_ask: bool = True) -> None:
        self.state = ScheduleStateStore()
        self.can_ask = can_ask
        self._start: datetime | None = None
        self._workflow: Workflow | None = None

    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        self._start = None
        self._workflow = None
        trigger = workflow.trigger
        if (
            workflow.type is not WorkflowType.SCHEDULED
            or not trigger.enabled
            or trigger.schedule is None
        ):
            return Quiet(
                f'"{workflow.name}" has no active schedule; nothing to do. Use "Repair schedules" in the app.'
            )
        schedule = parse_schedule(trigger.schedule)
        pending = self.state.read(workflow.id)
        boot_id = pending.boot_id
        if schedule.kind is ScheduleKind.AFTER_BOOT:
            boot_id = current_boot_id()
            if boot_id is not None and boot_id == pending.boot_id:
                return Quiet(
                    f'"{workflow.name}" already ran since the computer started.'
                )
        else:
            decision = self._calendar_decision(workflow, schedule, pending, now)
            if decision is not None:
                return decision
        if before_run := automatic.pre_run(
            workflow,
            now,
            can_ask=self.can_ask and desktop_available(),
            trigger_line="Schedule",
        ):
            return before_run
        self.state.write(workflow.id, ScheduleState(now, None, boot_id))
        self._start = now
        self._workflow = workflow
        return WAIT_AND_RUN if schedule.if_running == "queue" else RUN

    def _calendar_decision(
        self,
        workflow: Workflow,
        schedule: Schedule,
        pending: ScheduleState,
        now: datetime,
    ) -> Quiet | Skip | None:
        expression = calendar_expression(schedule)
        if expression is None:
            return None
        if schedule.if_running == "queue" and schedule.catch_up:
            return None
        grace = timedelta(minutes=2 + schedule.random_delay_minutes)
        start, end = pending.last_start, pending.last_end
        try:
            if (
                start is not None
                and end is not None
                and start <= end <= now <= end + grace
            ):
                occurrence = _next(expression, start)
                if occurrence is not None and occurrence <= end:
                    next_regular = _next(expression, end)
                    # A later regular tick takes precedence over an old overlap (S10).
                    if next_regular is None or now < next_regular:
                        if schedule.if_running == "skip":
                            self.state.write(
                                workflow.id, ScheduleState(boot_id=pending.boot_id)
                            )
                            return Skip(
                                Reason.ALREADY_RUNNING.value,
                                f'"{workflow.name}" is already running.',
                            )
                        return None
            if schedule.catch_up:
                return None
            occurrence = _next(expression, now - grace)
            if occurrence is not None and occurrence <= now:
                return None
        except HostError, ValueError:
            if schedule.catch_up:
                return None
            return Quiet(
                f'Could not check the schedule for "{workflow.name}". Use "Repair schedules" in the app.'
            )
        return Quiet(
            f'"{workflow.name}" missed its time and "Catch up missed runs" is off.'
        )

    def on_event(self, event: Event) -> None:
        if isinstance(event, RunStarted) and self._workflow is not None:
            automatic.notify_run_started(self._workflow, "Schedule")

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool:
        record = outcome.record
        if record is None:
            return False
        if self._start is not None:
            state = self.state.read(workflow.id)
            if state.last_start == self._start:
                if record.result is RunResult.SKIPPED:
                    self.state.write(workflow.id, ScheduleState(boot_id=state.boot_id))
                elif record.ended is not None:
                    self.state.write(workflow.id, replace(state, last_end=record.ended))
        if record.result is RunResult.FAILED and workflow.trigger.notify_on_failure:
            send_run_failed(workflow, record)
        return False
