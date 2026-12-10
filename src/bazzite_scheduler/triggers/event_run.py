"""Run hooks for Event workflows and manual condition checks."""

from datetime import datetime

from bazzite_scheduler.engine.events import Event
from bazzite_scheduler.engine.hooks import RUN, StartDecision
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import ItemList, Workflow
from bazzite_scheduler.triggers.automatic import check_conditions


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
