"""Render the editor's main states to PNG files (a script, not a test; research R15).

Run it from the repository root inside the Flatpak runtime under Broadway, with the same environment as the widget tests:

    sh scratchpad/wt.sh   # see the command in AGENTS.md; replace `python3 -m pytest ...` with `python3 tests/ui/screenshots.py`

Output goes to `build/screenshots/` (gitignored, never committed). Broadway offers at most about 1024x768, so the 1280x800 pictures come out smaller than asked; the file name says the size that was asked for and the script prints the size that was drawn.
"""

import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "workflows" / "ui"
OUT = ROOT / "build" / "screenshots"

# Isolate the stores before anything of the app is imported, and keep the accessibility bus out of Broadway.
_TMP = tempfile.mkdtemp(prefix="bs-shots-")
for _name in ("DATA", "CONFIG", "STATE", "CACHE"):
    os.environ[f"XDG_{_name}_HOME"] = f"{_TMP}/{_name.lower()}"
os.environ["BAZZITE_SCHEDULER_TEST_ACTIONS"] = "1"
os.environ["GTK_A11Y"] = "none"

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gsk, Gtk

SIZES = ((1280, 800), (600, 700))
SCHEMES = (("light", Adw.ColorScheme.FORCE_LIGHT), ("dark", Adw.ColorScheme.FORCE_DARK))


def pump(seconds: float = 0.4) -> None:
    context = GLib.MainContext.default()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        while context.iteration(False):
            pass
        time.sleep(0.01)


def pump_until(condition: Callable[[], bool], seconds: float = 5.0) -> None:
    context = GLib.MainContext.default()
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        while context.iteration(False):
            pass
        time.sleep(0.01)


def render(widget: Gtk.Widget, path: Path) -> tuple[int, int]:
    width, height = widget.get_width(), widget.get_height()
    paintable = Gtk.WidgetPaintable.new(widget)
    node = None
    # A widget draws nothing until its first frame has gone through the frame clock, which can take a moment.
    for _ in range(100):
        snapshot = Gtk.Snapshot()
        # The window paints its own background, which a snapshot of its content leaves out: the picture would be transparent there, and light text on a transparent PNG looks like a broken dark mode.
        found, color = widget.get_style_context().lookup_color("window_bg_color")
        if found:
            snapshot.append_color(color, Graphene.Rect().init(0, 0, width, height))
        paintable.snapshot(snapshot, width, height)
        node = snapshot.to_node()
        if node is not None:
            break
        pump(0.1)
    if node is None:
        raise RuntimeError(f"nothing to draw for a {width}x{height} widget")
    renderer = Gsk.CairoRenderer()
    renderer.realize_for_display(Gdk.Display.get_default())
    try:
        texture = renderer.render_texture(node, None)
        texture.save_to_png(str(path))
    finally:
        renderer.unrealize()
    return width, height


class Scenes:
    def __init__(self, window: Any, app: Any) -> None:
        self.window = window
        self.app = app
        self.dialogs: list[Adw.Dialog] = []

    def import_fixture(self, name: str, trusted: bool = True) -> str:
        workflow = self.app.store.import_bytes((FIXTURES / name).read_bytes())
        if trusted:
            self.app.store.set_trust(workflow.id)
        self.window.start_page.refresh(True)
        return str(workflow.id)

    def open(self, workflow_id: str) -> Any:
        self.window.open_workflow(workflow_id)
        pump_until(lambda: self.window.editor is not None)
        pump()
        return self.window.editor

    def close(self) -> None:
        for dialog in self.dialogs:
            dialog.force_close()
        self.dialogs.clear()
        pump(0.2)
        if self.window.editor is not None:
            self.window.go_back()
            pump_until(lambda: self.window.editor is None)
        pump(0.2)

    # Scenes: each returns after the state is set up; `close` resets between scenes.

    def start(self) -> None:
        self.import_fixture("two-card.json")
        self.import_fixture("three-step.json")
        self.import_fixture("untrusted.json", trusted=False)

    def empty_editor(self) -> None:
        from bazzite_scheduler.engine.model import WorkflowType

        self.window.create_workflow(WorkflowType.MANUAL)
        pump_until(lambda: self.window.editor is not None)
        pump()

    def two_cards(self) -> None:
        editor = self.open(self.import_fixture("two-card.json"))
        editor.set_bottom_pane_shown(True)

    def mismatch(self) -> None:
        self.open(self.import_fixture("mismatch.json"))

    def failed_run(self) -> None:
        editor = self.open(self.import_fixture("failing.json"))
        editor.set_bottom_pane_shown(True)
        editor.run()
        pump_until(lambda: editor.session.finished)
        pump(0.6)

    def review(self) -> None:
        editor = self.open(self.import_fixture("untrusted.json", trusted=False))
        editor.review()
        pump()
        if editor.review_dialog is not None:
            self.dialogs.append(editor.review_dialog)

    def show_when_run(self) -> None:
        from bazzite_scheduler.engine import events
        from bazzite_scheduler.engine.contract import FieldType, SettingField
        from bazzite_scheduler.ui.run_dialogs import ShowWhenRunDialog

        editor = self.open(self.import_fixture("two-card.json"))
        fields = (
            SettingField(key="user", label="User", type=FieldType.TEXT, default=""),
            SettingField(
                key="token",
                label="Token",
                type=FieldType.TEXT,
                default="",
                secret=True,
            ),
        )
        event = events.ShowWhenRun(
            "r1", datetime.now(UTC), 0, {"user": "me", "token": "[hidden]"}, fields
        )
        dialog = ShowWhenRunDialog(
            "Emit Text", event, lambda: [], lambda: [], lambda _answer: None
        )
        dialog.present(editor)
        self.dialogs.append(dialog)
        pump()

    def narrow_library(self) -> None:
        editor = self.open(self.import_fixture("two-card.json"))
        pump_until(lambda: editor.narrow)
        editor.library_toggle.set_active(True)
        pump(0.6)


SCENES: tuple[tuple[str, str, tuple[tuple[int, int], ...]], ...] = (
    ("start", "start", SIZES),
    ("empty-editor", "empty_editor", SIZES),
    ("two-cards", "two_cards", SIZES),
    ("mismatch", "mismatch", SIZES),
    ("failed-run", "failed_run", SIZES),
    ("review", "review", SIZES),
    ("show-when-run", "show_when_run", SIZES),
    ("narrow-library", "narrow_library", ((600, 700),)),
)


def shoot(scene: str, size: tuple[int, int], scheme_name: str) -> int:
    """One picture in a fresh application: Broadway can abort the whole process on some render nodes."""
    from bazzite_scheduler.ui.app import Application

    OUT.mkdir(parents=True, exist_ok=True)
    scheme = dict(SCHEMES)[scheme_name]
    method = next(m for n, m, _sizes in SCENES if n == scene)
    app = Application(
        application_id="io.github.dodotechhub.bazzitescheduler.shots",
        flags=Gio.ApplicationFlags.NON_UNIQUE,
    )
    app.register(None)
    app.activate()
    pump()
    window = app.window
    assert window is not None
    Adw.StyleManager.get_default().set_color_scheme(scheme)
    window.set_default_size(*size)
    fits = lambda: (window.get_width(), window.get_height()) == size  # noqa: E731
    pump_until(fits)
    getattr(Scenes(window, app), method)()
    pump_until(fits, 2.0)
    pump(0.5)
    path = OUT / f"{scene}-{size[0]}x{size[1]}-{scheme_name}.png"
    drawn = render(window.get_content(), path)
    print(f"{path.name}: drawn {drawn[0]}x{drawn[1]}", flush=True)
    app.syncer.wait()
    window.destroy()
    return 0


def main() -> int:
    """Without arguments: every picture, each in its own process. With `<scene> <WxH> <light|dark>`: that one picture."""
    if len(sys.argv) == 4:
        wide, high = sys.argv[2].split("x")
        return shoot(sys.argv[1], (int(wide), int(high)), sys.argv[3])
    failed = []
    total = 0
    for scheme_name, _scheme in SCHEMES:
        for name, _method, sizes in SCENES:
            for width, height in sizes:
                total += 1
                result = subprocess.run(
                    [sys.executable, __file__, name, f"{width}x{height}", scheme_name],
                    check=False,
                    timeout=120,
                )
                if result.returncode != 0:
                    failed.append(f"{name}-{width}x{height}-{scheme_name}")
    print(f"{total - len(failed)} of {total} pictures in {OUT}")
    for name in failed:
        print(f"failed: {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
