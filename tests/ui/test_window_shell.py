from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def test_window_has_the_named_regions(window: Any, find: Any) -> None:
    assert window.get_name() == "main-window"
    for name in ("toasts", "navigation", "workflows", "workflows-empty"):
        assert find(window, name) is not None, name


def test_start_list_shows_stored_workflows(
    app: Any, put_fixture: Any, find: Any, wait_idle: Any
) -> None:
    put_fixture("two-card.json")
    app.activate()
    wait_idle()
    assert find(app.window, "workflow-list").get_first_child() is not None
    app.window.destroy()


def test_close_saves_the_window_size(app: Any, wait_idle: Any) -> None:
    from bazzite_scheduler.storage import preferences

    app.activate()
    wait_idle()
    app.window.set_default_size(900, 700)
    app.window.close()
    assert preferences.load().window_width == 900


@pytest.mark.parametrize(
    ("context", "announced"),
    [(None, []), ("GtkTestATContext", []), ("GtkAtSpiContext", ["Saved"])],
)
def test_announce_needs_an_accessibility_bus(
    window: Any, monkeypatch: pytest.MonkeyPatch, context: str | None, announced: Any
) -> None:
    from types import SimpleNamespace

    from gi.repository import Gtk

    calls: list[str] = []
    monkeypatch.setattr(
        Gtk.Accessible, "announce", lambda _widget, text, _priority: calls.append(text)
    )
    fake = context and SimpleNamespace(__gtype__=SimpleNamespace(name=context))
    monkeypatch.setattr(window, "get_at_context", lambda: fake)
    window.announce("Saved")
    assert calls == announced
