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
