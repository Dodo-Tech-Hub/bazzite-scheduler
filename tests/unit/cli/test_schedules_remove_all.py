import io
import sys

import pytest

from bazzite_scheduler.cli.main import main
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import unit_sync
from tests.unit.triggers.test_unit_names import ID, PREFIX


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.mark.parametrize(
    ("stdin", "yes", "expected", "removed"),
    [
        (io.StringIO(), False, 2, False),
        (Terminal("\n"), False, 0, False),
        (Terminal("y\n"), False, 0, True),
        (io.StringIO(), True, 0, True),
    ],
)
def test_remove_all(
    stdin: io.StringIO,
    yes: bool,
    expected: int,
    removed: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls = []

    def remove_all(store: WorkflowStore) -> unit_sync.ScheduleSyncReport:
        calls.append(store)
        return unit_sync.ScheduleSyncReport(
            unit_changes=(
                unit_sync.UnitChange(ID, f"{PREFIX}.timer", "removed"),
                unit_sync.UnitChange(ID, f"{PREFIX}.service", "removed"),
            )
        )

    monkeypatch.setattr(unit_sync, "remove_all", remove_all)
    monkeypatch.setattr(sys, "stdin", stdin)
    args = ["schedules", "remove-all", "--yes"] if yes else ["schedules", "remove-all"]
    assert main(args) == expected
    assert bool(calls) == removed
    output = capsys.readouterr()
    if stdin.isatty():
        assert "Remove all schedules? Workflows are kept. [y/N] " in output.err
    if removed:
        assert output.out == "Removed 1 schedules. Workflows are kept.\n"
