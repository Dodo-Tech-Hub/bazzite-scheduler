"""Event launch writes its handoff before invoking a transient unit."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.event_state import EventStateStore
from bazzite_scheduler.triggers import event_watch
from bazzite_scheduler.triggers.event_detect import Occurrence

WORKFLOW = "00700000-0000-4000-8000-000000000001"
TOKEN = "13" * 16
NOW = datetime(2026, 12, 10, tzinfo=UTC)
ARGS = (
    "--user",
    "--collect",
    "--quiet",
    f"--unit=bazzite-scheduler-run-{TOKEN}",
    "--",
    "/usr/bin/flatpak",
    "run",
    "--command=bazzite-scheduler",
    "io.github.dodotechhub.bazzitescheduler",
    "run",
    WORKFLOW,
    "--trigger",
    "Event",
    "--event",
    TOKEN,
)


def test_event_details_stay_in_a_private_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state = EventStateStore(tmp_path)
    name = 'a name; "quoted"\n' + "x" * 64
    items = ItemList.of(Kind.TEXT, [name])
    occurrence = Occurrence(
        WORKFLOW, 0, name, {"event_app_name": name}, items, "1" * 64
    )
    monkeypatch.setattr(
        "bazzite_scheduler.triggers.event_watch.secrets.token_hex", lambda _: TOKEN
    )

    def inspect_handoff(command: bridge.HostCommand) -> bridge.HostResult:
        assert command == bridge.HostCommand("systemd-run", ARGS, timeout=10)
        pending = state.read_pending(TOKEN)
        assert pending is not None
        assert pending.workflow_id == WORKFLOW
        assert pending.event_index == 0
        assert pending.fingerprint == occurrence.fingerprint
        assert pending.fired == NOW
        cleaned = name.replace("\n", "")[:64]
        assert pending.label == cleaned
        assert pending.variables == {"event_app_name": cleaned}
        assert pending.items == ItemList.of(Kind.TEXT, [cleaned])
        path = tmp_path / "events" / "pending" / f"{TOKEN}.json"
        assert path.stat().st_mode & 0o777 == 0o600
        return bridge.HostResult(0, "", "")

    monkeypatch.setattr(bridge, "run", inspect_handoff)
    event_watch.launch_run(occurrence, state=state, now=NOW)


@pytest.mark.parametrize(
    ("workflow_id", "token"), [("not-a-uuid", TOKEN), (WORKFLOW, TOKEN + "\n")]
)
def test_invalid_launch_identifiers_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workflow_id: str, token: str
) -> None:
    state = EventStateStore(tmp_path)
    occurrence = Occurrence(
        workflow_id, 0, "Wake from sleep", {}, ItemList.empty(), "1" * 64
    )
    monkeypatch.setattr(
        "bazzite_scheduler.triggers.event_watch.secrets.token_hex", lambda _: token
    )

    def unexpected_launch(command: bridge.HostCommand) -> bridge.HostResult:
        raise AssertionError("Invalid identifiers must not reach the host")

    monkeypatch.setattr(bridge, "run", unexpected_launch)
    with pytest.raises(ValueError):
        event_watch.launch_run(occurrence, state=state, now=NOW)
    assert not (tmp_path / "events").exists()


def test_failed_launch_cleans_up_the_pending_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state = EventStateStore(tmp_path)
    occurrence = Occurrence(
        WORKFLOW, 0, "Wake from sleep", {}, ItemList.empty(), "1" * 64
    )
    monkeypatch.setattr(
        "bazzite_scheduler.triggers.event_watch.secrets.token_hex", lambda _: TOKEN
    )
    monkeypatch.setattr(bridge, "run", lambda _: bridge.HostResult(1, "", "failed"))

    with pytest.raises(bridge.HostError):
        event_watch.launch_run(occurrence, state=state, now=NOW)

    assert state.read_pending(TOKEN) is None
