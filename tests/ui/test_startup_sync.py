from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler import triggers


def test_start_syncs_every_workflow_once_without_only(
    monkeypatch: pytest.MonkeyPatch, put_fixture: Any, make_app: Any
) -> None:
    first = put_fixture("two-card.json")
    second = put_fixture("three-step.json")
    calls: list[tuple[list[str], str | None]] = []

    def fake(workflows: Any, only: str | None = None) -> list[Any]:
        calls.append(([w.id for w in workflows], only))
        return []

    monkeypatch.setattr(triggers, "sync_all", fake)
    app = make_app()
    app.syncer.wait()
    assert len(calls) == 1
    ids, only = calls[0]
    assert sorted(ids) == sorted([first, second])
    assert only is None


def test_shutdown_waits_for_a_running_sync_but_only_so_long(
    monkeypatch: pytest.MonkeyPatch, make_app: Any
) -> None:
    import threading
    import time

    from bazzite_scheduler.ui import app as app_module

    release = threading.Event()
    finished: list[bool] = []

    def slow(workflows: Any, only: str | None = None) -> list[Any]:
        release.wait(5)
        finished.append(True)
        return []

    monkeypatch.setattr(triggers, "sync_all", slow)
    app = make_app()
    app.syncer.sync_triggers("x")
    # A stuck sync does not hold the quit for ever.
    monkeypatch.setattr(app_module, "SHUTDOWN_SYNC_SECONDS", 0.2)
    start = time.monotonic()
    app._on_shutdown(app)
    assert time.monotonic() - start < 2
    assert not finished
    # A sync that finishes in time is waited for.
    threading.Timer(0.1, release.set).start()
    monkeypatch.setattr(app_module, "SHUTDOWN_SYNC_SECONDS", 3)
    app._on_shutdown(app)
    assert finished
