"""Event and condition switches reject invalid invocation before any workflow runs."""

import pytest

from tests.integration.support import install_fixture, run_cli

TOKEN = "0123456789abcdef" * 2


@pytest.mark.parametrize(
    "options",
    [
        ("--trigger", "Event"),
        ("--event", TOKEN),
        ("--event", ""),
        ("--trigger", "Event", "--event", TOKEN + "\n"),
        ("--trigger", "Event", "--event", TOKEN.upper()),
    ],
)
def test_invalid_event_options(options: tuple[str, ...]) -> None:
    result = run_cli("run", "unused", *options)

    assert result.returncode == 2
    assert "--event" in result.stderr


@pytest.mark.parametrize("trigger", ["Schedule", "Folder change", "Event"])
def test_automatic_triggers_reject_manual_condition_switch(trigger: str) -> None:
    event_args = ("--event", TOKEN) if trigger == "Event" else ()
    result = run_cli(
        "run", "unused", "--trigger", trigger, "--check-conditions", *event_args
    )

    assert result.returncode == 2
    assert f"--check-conditions cannot be used with {trigger}" in result.stderr


def test_event_does_not_run_before_the_watcher_is_wired() -> None:
    workflow_id = install_fixture("emit-a-b.json")
    result = run_cli("run", workflow_id, "--trigger", "Event", "--event", TOKEN)

    assert result.returncode == 0
    assert result.stdout == ""
    assert f"event {TOKEN} was not found" in result.stderr


def test_watcher_reports_missing_workflow_store() -> None:
    result = run_cli("watch-events")

    assert result.returncode == 1
    assert "event watcher could not read" in result.stderr


def test_watcher_sigterm_requests_graceful_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import signal
    from threading import Event

    from bazzite_scheduler.cli import main as cli
    from bazzite_scheduler.storage.workflows import WorkflowStore
    from bazzite_scheduler.triggers import event_watch

    def stop_watcher(store: WorkflowStore, *, stop: Event) -> int:
        assert not stop.is_set()
        signal.raise_signal(signal.SIGTERM)
        assert stop.is_set()
        return 0

    previous = signal.getsignal(signal.SIGTERM)
    monkeypatch.setattr(event_watch, "watch", stop_watcher)
    assert cli.main(["watch-events"]) == 0
    assert signal.getsignal(signal.SIGTERM) == previous
