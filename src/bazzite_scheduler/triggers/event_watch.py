"""Hand detected events to independent transient systemd runs."""

import secrets
import unicodedata
from contextlib import suppress
from datetime import UTC, datetime

from bazzite_scheduler.engine.model import UUID_PATTERN, ItemList, Kind
from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.event_state import (
    EVENT_TOKEN,
    EventStateStore,
    PendingEvent,
)
from bazzite_scheduler.triggers.event_detect import Occurrence


def _clean_text(value: str) -> str:
    return "".join(
        char
        for char in value
        if unicodedata.category(char) not in {"Cc", "Cs", "Zl", "Zp"}
    )[:64]


def launch_run(
    occurrence: Occurrence,
    *,
    state: EventStateStore | None = None,
    now: datetime | None = None,
) -> None:
    """Write the occurrence, then invoke systemd with only its workflow ID and token."""
    if not UUID_PATTERN.fullmatch(occurrence.workflow_id):
        raise ValueError("Invalid workflow ID.")
    token = secrets.token_hex(16)
    if not EVENT_TOKEN.fullmatch(token):
        raise ValueError("Invalid event token.")
    state = state if state is not None else EventStateStore()
    fired = now if now is not None else datetime.now(UTC)
    items = occurrence.items
    if items.kind is Kind.TEXT:
        items = ItemList.of(Kind.TEXT, map(_clean_text, items.values))
    state.write_pending(
        token,
        PendingEvent(
            occurrence.workflow_id,
            occurrence.event_index,
            _clean_text(occurrence.label),
            {name: _clean_text(value) for name, value in occurrence.variables.items()},
            items,
            fired,
        ),
    )
    command = bridge.HostCommand(
        "systemd-run",
        (
            "--user",
            "--collect",
            "--quiet",
            f"--unit=bazzite-scheduler-run-{token}",
            "--",
            "/usr/bin/flatpak",
            "run",
            "--command=bazzite-scheduler",
            "io.github.dodotechhub.bazzitescheduler",
            "run",
            occurrence.workflow_id,
            "--trigger",
            "Event",
            "--event",
            token,
        ),
        timeout=10,
    )
    try:
        result = bridge.run(command)
        if result.exit_status:
            raise bridge.HostError(
                f"Could not launch event run (exit {result.exit_status})."
            )
    except bridge.HostError:
        with suppress(OSError):
            state.delete_pending(token)
        raise
