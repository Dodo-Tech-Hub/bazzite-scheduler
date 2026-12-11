"""Run desktop launches with Gio MIME checks and desktop notifications."""

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from bazzite_scheduler.engine.events import Event, RunStarted  # noqa: E402
from bazzite_scheduler.engine.hooks import TypeRules  # noqa: E402
from bazzite_scheduler.engine.launch import RunOutcome, open_workflow, start_run  # noqa: E402
from bazzite_scheduler.engine.model import (  # noqa: E402
    ItemList,
    Reason,
    RunResult,
    Trigger,
    WorkflowType,
)
from bazzite_scheduler.engine.notifications import (  # noqa: E402
    Notification,
    NotificationAction,
    NotificationButton,
)
from bazzite_scheduler.engine.questions import Answerer  # noqa: E402
from bazzite_scheduler.engine.registry import Registry  # noqa: E402
from bazzite_scheduler.engine.runner import RunControl  # noqa: E402
from bazzite_scheduler.storage.workflows import WorkflowLoadError, WorkflowNotFound  # noqa: E402
from bazzite_scheduler.triggers.desktop_entries import desktop_settings  # noqa: E402
from bazzite_scheduler.triggers.desktop_input import (  # noqa: E402
    QUICK_ACTION_TRIGGERS,
    DesktopInputHooks,
)
from bazzite_scheduler.ui.notifications import APP_ID, send, withdraw  # noqa: E402

if TYPE_CHECKING:
    from bazzite_scheduler.ui.progress_window import ProgressWindow


def _content_type(path: str) -> str:
    try:
        file = Gio.File.new_for_path(path)
        info = file.query_info(
            "standard::content-type", Gio.FileQueryInfoFlags.NONE, None
        )
    except GLib.Error:
        return ""
    value = info.get_content_type()
    return str(value) if value else ""


def _finished(application: Gio.Application, outcome: RunOutcome) -> None:
    record = outcome.record
    if record is None:
        return
    if record.result is RunResult.FAILED:
        target = f"{record.workflow_id}/{record.run_id}"
        send(
            Notification(
                id=f"failed-{record.workflow_id}",
                title=f"{record.workflow_name} failed",
                body=record.message or "Open the run log for details.",
                default_action=NotificationAction("app.show-run", target),
                buttons=(NotificationButton("Show Details", "app.show-run", target),),
            ),
            application,
        )
    elif record.result is RunResult.SKIPPED and record.reason is Reason.ALREADY_RUNNING:
        send(
            Notification(
                id=f"skipped-{record.workflow_id}",
                title=f"{record.workflow_name} is already running.",
                body="",
            ),
            application,
        )


def run_from_desktop(
    ref: str,
    *,
    registry: Registry,
    types: Mapping[WorkflowType, TypeRules],
    trigger: Trigger,
    items: ItemList,
    observers: Sequence[Callable[[Event], None]],
    working_dir: Path,
    overrides: Mapping[str, str],
    control: RunControl,
    no_interaction: bool,
    answerer: Answerer,
) -> RunOutcome:
    progress_application = None
    try:
        settings = desktop_settings(open_workflow(ref, registry))
    except WorkflowNotFound, WorkflowLoadError, OSError:
        settings = None
    if settings is not None and settings.show_progress_window:
        try:
            from bazzite_scheduler.ui.progress_window import new_application

            progress_application = new_application()
        except ImportError, ValueError:
            pass
    application = progress_application or Gio.Application.new(
        APP_ID, Gio.ApplicationFlags.NON_UNIQUE
    )
    try:
        registered = application.register(None)
    except GLib.Error:
        registered = False
    loop = GLib.MainLoop()
    started: RunStarted | None = None
    timer = 0
    notified: str | None = None
    window: ProgressWindow | None = None
    run_finished = False

    def window_closed(_window: ProgressWindow) -> bool:
        nonlocal window
        window = None
        if run_finished:
            loop.quit()
        return False

    def stop(_action: Gio.SimpleAction, target: GLib.Variant) -> None:
        if started is not None and target.get_string() == started.workflow_id:
            control.stop()

    action = Gio.SimpleAction.new("stop-run", GLib.VariantType.new("s"))
    action.connect("activate", stop)
    application.add_action(action)

    def show_running(event: RunStarted) -> bool:
        nonlocal timer, notified
        timer = 0
        notification_id = f"running-{event.workflow_id}"
        if send(
            Notification(
                id=notification_id,
                title=f"{event.workflow_name} is running",
                body="",
                buttons=(
                    NotificationButton("Stop", "app.stop-run", event.workflow_id),
                ),
            ),
            application,
        ):
            notified = notification_id
        return False

    def started_on_main(event: RunStarted) -> bool:
        nonlocal started, timer, window
        started = event
        if progress_application is not None:
            from bazzite_scheduler.ui.progress_window import ProgressWindow

            window = ProgressWindow(
                progress_application,
                event.workflow_name,
                event.action_count,
                control.stop,
            )
            window.connect("close-request", window_closed)
            window.present()
        if registered:
            timer = GLib.timeout_add(3000, show_running, event)
        return False

    def observe_in_window(event: Event) -> bool:
        if window is not None:
            window.observe(event)
        return False

    def observe(event: Event) -> None:
        if isinstance(event, RunStarted):
            GLib.idle_add(started_on_main, event)
        elif progress_application is not None:
            GLib.idle_add(observe_in_window, event)

    def finish_on_main(future: Future[RunOutcome]) -> bool:
        nonlocal run_finished
        run_finished = True
        if timer:
            GLib.source_remove(timer)
        if notified is not None:
            withdraw(application, notified)
        if future.exception() is not None:
            loop.quit()
            return False
        outcome = future.result()
        if registered:
            _finished(application, outcome)
        if window is None:
            loop.quit()
        else:
            window.finish(outcome.record)
        return False

    def done(future: Future[RunOutcome]) -> None:
        GLib.idle_add(finish_on_main, future)

    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(
            start_run,
            ref,
            registry=registry,
            types=types,
            trigger=trigger,
            items=items,
            observers=(*observers, observe),
            working_dir=working_dir,
            overrides=overrides,
            control=control,
            no_interaction=no_interaction,
            answerer=answerer,
            hooks=DesktopInputHooks(_content_type)
            if trigger in QUICK_ACTION_TRIGGERS
            else None,
        )
        future.add_done_callback(done)
        loop.run()
        return future.result()
