"""Deterministic clock and host commands for trigger tests."""

import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from bazzite_scheduler.host.bridge import HostCommand, HostError, HostResult
from bazzite_scheduler.triggers.event_detect import Occurrence
from bazzite_scheduler.triggers.probes import ClockPair


@dataclass
class FakeBridge:
    responses: dict[
        tuple[str, ...], HostResult | HostError | list[HostResult | HostError]
    ] = field(default_factory=dict)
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
        if isinstance(result, list):
            if not result:
                raise AssertionError(f"No scripted host reply left: {argv!r}")
            result = result.pop(0)
        if isinstance(result, HostError):
            raise result
        return result


@dataclass
class FakeClock:
    current: datetime
    monotonic: float = 0.0
    boottime: float = 0.0

    def now(self) -> datetime:
        return self.current

    def pair(self) -> ClockPair:
        return ClockPair(self.monotonic, self.boottime)

    def advance(self, delta: timedelta) -> None:
        self.current += delta
        self.monotonic += delta.total_seconds()
        self.boottime += delta.total_seconds()


@dataclass
class FakeLauncher:
    occurrences: list[Occurrence] = field(default_factory=list)

    def __call__(self, occurrence: Occurrence) -> None:
        self.occurrences.append(occurrence)
