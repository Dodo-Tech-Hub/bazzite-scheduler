"""FR-010: a second activation presents the window that exists."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def test_a_second_activate_creates_no_second_window(
    app: Any, window: Any, wait_idle: Any
) -> None:
    first = app.window
    app.activate()
    app.activate()
    wait_idle()
    assert app.window is first
    assert len(app.get_windows()) == 1


def test_a_second_process_with_the_same_id_is_remote() -> None:
    from gi.repository import GLib

    from bazzite_scheduler.ui.app import Application

    first = Application(application_id="io.github.dodotechhub.bazzitescheduler.t900")
    try:
        first.register(None)
    except GLib.Error:
        pytest.skip("no session bus name can be owned here")
    second = Application(application_id="io.github.dodotechhub.bazzitescheduler.t900")
    second.register(None)
    assert not first.get_is_remote()
    assert second.get_is_remote()
