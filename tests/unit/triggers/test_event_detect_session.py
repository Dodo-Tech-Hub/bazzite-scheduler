"""Session start and a confirmed wake are one-tick events."""

import pytest

from bazzite_scheduler.triggers.event_detect import Readings, step
from tests.unit.triggers.test_event_detect_changes import _workflow


@pytest.mark.parametrize("session", ["desktop", "gaming"])
def test_session_start_only_matches_its_configured_session(session: str) -> None:
    matching = _workflow({"kind": "session_started", "session": session})
    other = _workflow(
        {
            "kind": "session_started",
            "session": "gaming" if session == "desktop" else "desktop",
        }
    )
    current = Readings(session_start="desktop" if session == "desktop" else "gaming")
    [fired], armed = step(None, current, [other, matching], {})
    expected = "Desktop Mode" if session == "desktop" else "Gaming Mode"
    assert fired.label == f"Session started: {expected}"
    assert not step(current, Readings(), [matching], armed)[0]


def test_wake_can_fire_with_other_edges_rebaselined() -> None:
    workflow = _workflow({"kind": "wake"})
    _, armed = step(None, Readings(), [workflow], {})
    [fired], armed = step(None, Readings(slept=True), [workflow], armed)
    assert fired.label == "Wake from sleep"
    assert not step(Readings(slept=True), Readings(), [workflow], armed)[0]
