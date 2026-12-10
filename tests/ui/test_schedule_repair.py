"""Startup schedule repair, menu actions, and destructive confirmation."""

from collections.abc import Iterator
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler import triggers
from bazzite_scheduler.triggers import SyncProblem, unit_sync


def _widgets(root: Any) -> Iterator[Any]:
    yield root
    child = root.get_first_child()
    while child is not None:
        yield from _widgets(child)
        child = child.get_next_sibling()


@pytest.mark.parametrize("orphans", [[], ["bazzite-scheduler-orphan.timer"]])
def test_startup_repairs_before_showing_banner(
    orphans: list[str], monkeypatch: pytest.MonkeyPatch, make_app: Any, wait_idle: Any
) -> None:
    calls: list[str] = []

    def startup_sync(workflows: Any, only: str | None = None) -> list[SyncProblem]:
        assert only is None
        calls.append("sync")
        return [SyncProblem(None, "unit", "Transient problem")]

    def status(workflows: Any) -> tuple[list[unit_sync.WorkflowStatus], list[str]]:
        calls.append("status")
        return [], orphans

    monkeypatch.setattr(triggers, "sync_all", startup_sync)
    monkeypatch.setattr(unit_sync, "status", status)
    app = make_app()
    app.syncer.wait()
    app.activate()
    window = app.window
    assert window is not None
    try:
        assert wait_idle(lambda: calls[:2] == ["sync", "status"])
        banner = window.start_page.repair
        assert banner.get_revealed() == bool(orphans)
        assert banner.get_button_label() == "Repair Schedules"
        assert window.last_toast is None
    finally:
        app.syncer.wait()
        window.destroy()


def test_repair_action_and_remove_confirmation(
    monkeypatch: pytest.MonkeyPatch, make_app: Any, wait_idle: Any, accessible: Any
) -> None:
    calls: list[str] = []
    orphans = ["bazzite-scheduler-orphan.timer"]

    def repair(workflows: Any) -> unit_sync.ScheduleSyncReport:
        calls.append("repair")
        orphans.clear()
        return unit_sync.ScheduleSyncReport(changes=("Removed orphan.",))

    def remove(store: Any) -> unit_sync.ScheduleSyncReport:
        calls.append("remove")
        return unit_sync.ScheduleSyncReport()

    monkeypatch.setattr(triggers, "sync_all", lambda *_: [])
    monkeypatch.setattr(unit_sync, "status", lambda _: ([], list(orphans)))
    monkeypatch.setattr(unit_sync, "sync", repair)
    monkeypatch.setattr(unit_sync, "remove_all", remove)
    app = make_app()
    app.activate()
    window = app.window
    assert window is not None
    try:
        assert wait_idle(lambda: window.start_page.repair.get_revealed())
        menu_button = next(
            widget
            for widget in _widgets(window.start_page)
            if accessible(widget).get("label") == "Main Menu"
        )
        menu = menu_button.get_menu_model()
        items = {
            menu.get_item_attribute_value(
                index, "action"
            ).get_string(): menu.get_item_attribute_value(index, "label").get_string()
            for index in range(menu.get_n_items())
        }
        assert items["app.repair-schedules"] == "Repair Schedules"
        assert items["app.remove-all-schedules"] == "Remove All Schedules"
        app.activate_action("repair-schedules", None)
        assert wait_idle(lambda: window.last_toast is not None)
        assert window.last_toast.get_title() == "Schedules repaired."
        assert not window.start_page.repair.get_revealed()

        app.activate_action("remove-all-schedules", None)
        assert wait_idle(lambda: window.get_visible_dialog() is not None)
        dialog = window.get_visible_dialog()
        assert dialog.get_heading() == "Remove all schedules?"
        assert "Your workflows and run history are kept." in dialog.get_body()
        assert dialog.get_default_response() == "cancel"
        dialog.emit("response", "cancel")
        dialog.close()
        assert wait_idle(lambda: window.get_visible_dialog() is None)
        assert calls == ["repair"]

        app.activate_action("remove-all-schedules", None)
        assert wait_idle(lambda: window.get_visible_dialog() is not None)
        dialog = window.get_visible_dialog()
        dialog.emit("response", "remove")
        dialog.close()
        assert wait_idle(
            lambda: (
                window.last_toast.get_title()
                == "Schedules removed. Workflows are kept."
            )
        )
        assert calls == ["repair", "remove"]
    finally:
        app.syncer.wait()
        window.destroy()
