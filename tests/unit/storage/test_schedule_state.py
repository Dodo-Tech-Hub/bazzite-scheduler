import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.storage.schedule_state import ScheduleState, ScheduleStateStore
from tests.unit.triggers.test_unit_names import ID


def test_schedule_state_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "schedules"
    store = ScheduleStateStore(root)
    path = root / f"{ID}.json"
    assert store.read(ID) == ScheduleState()
    assert store.list_ids() == ()
    now = datetime(2026, 12, 24, tzinfo=UTC)
    state = ScheduleState(now, now, "boot-id")
    store.write(ID, state)
    (root / "unrelated.json").write_text("{}")
    assert store.list_ids() == (ID,)
    assert path.stat().st_mode & 0o777 == 0o600
    assert store.read(ID) == state

    def interrupted_replace(source: Path, target: Path) -> None:
        raise OSError("interrupted")

    with monkeypatch.context() as context:
        context.setattr(os, "replace", interrupted_replace)
        with pytest.raises(OSError, match="interrupted"):
            store.write(ID, ScheduleState())
    assert store.read(ID) == state
    assert sorted(root.iterdir()) == [path, root / "unrelated.json"]
    store.delete(ID)
    store.delete(ID)
    assert store.read(ID) == ScheduleState()
