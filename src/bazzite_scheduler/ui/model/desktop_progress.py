"""Progress state for a desktop-started run."""

from dataclasses import dataclass

from bazzite_scheduler.engine.events import (
    ActionFailed,
    ActionFinished,
    ActionSkipped,
    ActionStarted,
    Event,
)
from bazzite_scheduler.engine.model import RunRecord, RunResult


@dataclass
class DesktopProgress:
    run_id: str
    total: int
    current: str = "Starting…"
    completed: int = 0

    @property
    def fraction(self) -> float:
        return self.completed / self.total if self.total else 0

    @property
    def text(self) -> str:
        return f"{self.completed} of {self.total} actions"

    def observe(self, event: Event) -> None:
        if event.run_id != self.run_id:
            return
        if isinstance(event, ActionStarted):
            self.current = event.name
        elif isinstance(event, ActionFinished | ActionSkipped):
            self.completed = min(self.completed + 1, self.total)
        elif isinstance(event, ActionFailed):
            self.current = event.message

    def finish(self, record: RunRecord | None) -> bool:
        """Return whether to keep the window open with the failure message."""
        if record is None or record.result is not RunResult.FAILED:
            return False
        self.current = record.message or "Open the run log for details."
        return True
