"""FR-010: a second activation presents the window that exists."""

import subprocess
import sys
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


def test_a_second_process_with_the_same_id_is_remote(wait_idle: Any) -> None:
    from gi.repository import GLib

    from bazzite_scheduler.ui.app import Application

    first = Application(application_id="io.github.dodotechhub.bazzitescheduler.t900")
    try:
        first.register(None)
    except GLib.Error:
        pytest.skip("no session bus name can be owned here")
    assert not first.get_is_remote()
    # A second object in this process shares the first object's D-Bus connection and cannot export the same path.
    probe = """
import sys
from gi.repository import Gio
second = Gio.Application(application_id=sys.argv[1])
second.register(None)
assert second.get_is_remote()
assert second.has_action("preferences")
"""
    with subprocess.Popen(
        [sys.executable, "-c", probe, first.get_application_id()]
    ) as child:
        if not wait_idle(lambda: child.poll() is not None, seconds=5):
            child.kill()
            pytest.fail("The second process did not finish registering")
        assert child.returncode == 0
    first.syncer.wait()
