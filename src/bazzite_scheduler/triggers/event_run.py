"""Run hooks for Event workflows and manual condition checks."""

from dataclasses import replace
from datetime import datetime

from bazzite_scheduler.engine.events import Event, RunStarted
from bazzite_scheduler.engine.hooks import RUN, Quiet, RunWith, StartDecision
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import ItemList, RunResult, Workflow, WorkflowType
from bazzite_scheduler.engine.runner import desktop_available
from bazzite_scheduler.storage.event_state import EventRunState, EventStateStore
from bazzite_scheduler.triggers.automatic import (
    check_conditions,
    notify_run_started,
    pre_run,
)
from bazzite_scheduler.triggers.event_model import (
    event_fingerprint,
    parse_event_settings,
)
from bazzite_scheduler.triggers.failure_notice import send_run_failed


class EventRunHooks:
    """Claim a pending event and start its saved workflow once."""

    def __init__(
        self, token: str, state: EventStateStore | None = None, *, can_ask: bool = True
    ) -> None:
        self.token = token
        self.state = state if state is not None else EventStateStore()
        self.can_ask = can_ask
        self._notice: tuple[Workflow, str] | None = None

    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        self._notice = None
        pending = self.state.consume_pending(self.token, workflow.id)
        if pending is None:
            return Quiet(f"event {self.token} was not found; nothing to do.")
        raw = workflow.trigger.extra.get("event")
        if (
            workflow.type is not WorkflowType.EVENT
            or not workflow.trigger.enabled
            or raw is None
        ):
            return Quiet(
                f'"{workflow.name}" has no active event trigger; nothing to do.'
            )
        settings = parse_event_settings(raw)
        if pending.event_index >= len(settings.events):
            return Quiet(f"event {self.token} was not found; nothing to do.")
        if pending.fingerprint != event_fingerprint(
            settings.events[pending.event_index]
        ):
            return Quiet(f"event {self.token} changed; nothing to do.")
        line = f"Event: {pending.label}"
        if decision := pre_run(
            workflow,
            now,
            can_ask=self.can_ask and desktop_available(),
            trigger_line=line,
        ):
            return (
                decision
                if isinstance(decision, Quiet)
                else replace(decision, event=pending.label)
            )
        self._notice = workflow, line
        return RunWith(
            pending.items,
            {**pending.variables, "event_name": pending.label},
            wait=settings.if_running == "queue",
            event=pending.label,
        )

    def on_event(self, event: Event) -> None:
        if isinstance(event, RunStarted):
            self.state.write_run(event.workflow_id, EventRunState(event.time))
            if self._notice is not None:
                notify_run_started(*self._notice)

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool:
        record = outcome.record
        if (
            record
            and record.result is RunResult.FAILED
            and workflow.trigger.notify_on_failure
        ):
            send_run_failed(workflow, record)
        return False


class ConditionCheckHooks:
    """Evaluate run conditions for a manual run that requested them."""

    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        return check_conditions(workflow, now) or RUN

    def on_event(self, event: Event) -> None:
        pass

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool:
        return False
