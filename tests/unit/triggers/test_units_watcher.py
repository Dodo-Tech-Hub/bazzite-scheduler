"""The app-wide service renders the watcher contract without workflow input."""

from pathlib import Path

from bazzite_scheduler.triggers.units import is_owned_name, render_watcher


def test_render_watcher() -> None:
    fixture = (
        Path(__file__).resolve().parents[2]
        / "fixtures"
        / "units"
        / "bazzite-scheduler-events.service"
    )
    assert is_owned_name(fixture.name)
    assert render_watcher() == fixture.read_text(encoding="utf-8")
