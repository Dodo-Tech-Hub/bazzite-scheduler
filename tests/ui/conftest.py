"""Widget test fixtures; `gi` is imported only inside fixtures so collection works without it."""

import itertools
import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent.parent / "fixtures" / "workflows"


@pytest.fixture(scope="session", autouse=True)
def gtk_display() -> None:
    """Open the display once, before the per-test fixtures move XDG_RUNTIME_DIR (a Broadway socket lives there)."""
    # Gtk.Accessible.announce crashes without an accessibility bus (Broadway); the none backend skips it.
    os.environ.setdefault("GTK_A11Y", "none")
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk
    except ImportError, ValueError:
        return
    Gtk.init_check()
    record_accessible_properties(Gtk)


# GTK_A11Y=none keeps the accessible state out of reach of AT-SPI, so every update_property call is also recorded here.
ACCESSIBLE: dict[Any, dict[str, str]] = {}


def record_accessible_properties(gtk: Any) -> None:
    original = gtk.Accessible.update_property
    if getattr(original, "recorded", False):
        return

    def update_property(self: Any, properties: Any, values: Any) -> None:
        # Widgets are hashed by identity; the dict keeps them alive, which a short test session does not mind.
        names = ACCESSIBLE.setdefault(self, {})
        for prop, value in zip(properties, values, strict=True):
            names[prop.value_nick] = value
        original(self, properties, values)

    update_property.recorded = True  # type: ignore[attr-defined]
    gtk.Accessible.update_property = update_property


@pytest.fixture
def accessible() -> Callable[[Any], dict[str, str]]:
    """The accessible properties set on a widget so far: {"label": ..., "description": ...}."""
    return lambda widget: dict(ACCESSIBLE.get(widget, {}))


@pytest.fixture
def wait_idle() -> Callable[..., bool]:
    """Run the main loop until `condition()` holds (or `seconds` pass); with no condition, drain pending events."""

    def wait(condition: Callable[[], bool] | None = None, seconds: float = 3.0) -> bool:
        from gi.repository import GLib

        context = GLib.MainContext.default()
        deadline = time.monotonic() + seconds
        while True:
            while context.iteration(False):
                pass
            if condition is None or condition():
                return True
            if time.monotonic() > deadline:
                return False
            time.sleep(0.01)

    return wait


@pytest.fixture
def store() -> Any:
    from bazzite_scheduler.storage.workflows import WorkflowStore

    return WorkflowStore()


@pytest.fixture
def put_fixture(store: Any) -> Callable[[str], str]:
    """Copy `tests/fixtures/workflows/ui/<name>` into the store through the importer; returns the workflow id."""

    def put(name: str) -> str:
        data = (FIXTURES / "ui" / name).read_bytes()
        return str(store.import_bytes(data).id)

    return put


_counter = itertools.count()


@pytest.fixture
def make_app() -> Callable[[], Any]:
    """Build and register an application with its own id, so tests never claim the real one (only the single-instance test does)."""

    def make() -> Any:
        from gi.repository import Gio

        from bazzite_scheduler.ui.app import Application

        application = Application(
            application_id=f"io.github.dodotechhub.bazzitescheduler.t{next(_counter)}",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        application.register(None)
        return application

    return make


@pytest.fixture
def app(make_app: Callable[[], Any]) -> Iterator[Any]:
    application = make_app()
    yield application
    application.syncer.wait()


@pytest.fixture
def window(app: Any, wait_idle: Callable[..., bool]) -> Iterator[Any]:
    app.activate()
    wait_idle()
    assert app.window is not None
    yield app.window
    if app.window is not None:
        app.window.destroy()


def find_widget(root: Any, name: str) -> Any | None:
    """The first descendant (or `root`) whose widget name is `name`."""
    if root.get_name() == name:
        return root
    child = root.get_first_child()
    while child is not None:
        found = find_widget(child, name)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


@pytest.fixture
def find() -> Callable[[Any, str], Any | None]:
    return find_widget
