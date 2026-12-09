"""Deterministic clock and host commands for trigger tests."""

import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from bazzite_scheduler.host.bridge import HostCommand, HostError, HostResult


@dataclass
class FakeBridge:
    responses: dict[tuple[str, ...], HostResult | HostError] = field(
        default_factory=dict
    )
    calls: list[HostCommand] = field(default_factory=list)

    def __call__(
        self,
        command: HostCommand,
        *,
        stop: threading.Event | None = None,
        deadline: float | None = None,
    ) -> HostResult:
        self.calls.append(command)
        argv = (command.program, *command.args)
        if argv not in self.responses:
            raise AssertionError(f"Unexpected host command: {argv!r}")
        result = self.responses[argv]
        if isinstance(result, HostError):
            raise result
        return result


@dataclass
class FakeClock:
    current: datetime

    def now(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta) -> None:
        self.current += delta
