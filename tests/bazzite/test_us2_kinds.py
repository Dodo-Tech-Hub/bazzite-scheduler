"""Check schedule unit fixtures with the installed systemd tools."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.owned_files import owner_of
from bazzite_scheduler.triggers.schedule import ScheduleKind
from bazzite_scheduler.triggers.systemd import analyze_calendar
from bazzite_scheduler.triggers.units import unit_names

pytestmark = pytest.mark.bazzite
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "units"
BASE_TIME = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.mark.parametrize("kind", list(ScheduleKind))
def test_verify_units(kind: ScheduleKind, tmp_path: Path) -> None:
    timer = kind != ScheduleKind.AT_LOGIN
    service = FIXTURES / ("schedule.service" if timer else "at_login.service")
    workflow_id = owner_of(service)
    assert workflow_id is not None
    fixtures = (service, FIXTURES / f"{kind}.timer") if timer else (service,)
    files = []
    for name, fixture in zip(unit_names(workflow_id, kind), fixtures, strict=True):
        target = tmp_path / name
        target.write_bytes(fixture.read_bytes())
        files.append(str(target))

    # The verify command creates a test manager, and disabling generators and using an explicit unit path keeps it independent of the real manager and user config.
    result = bridge.run(
        bridge.HostCommand(
            "systemd-analyze",
            ("--user", "--generators=no", "--man=no", "verify", *files),
            env={"SYSTEMD_UNIT_PATH": f"{tmp_path}:/usr/lib/systemd/user"},
            timeout=10,
        )
    )
    assert result.exit_status == 0, result.stderr


@pytest.mark.parametrize(
    "kind",
    [
        kind
        for kind in ScheduleKind
        if kind not in (ScheduleKind.AT_LOGIN, ScheduleKind.AFTER_BOOT)
    ],
)
def test_calendar_elapses(kind: ScheduleKind) -> None:
    timer = (FIXTURES / f"{kind}.timer").read_text()
    expression = next(
        line.removeprefix("OnCalendar=")
        for line in timer.splitlines()
        if line.startswith("OnCalendar=")
    )
    result = analyze_calendar(expression, 3, BASE_TIME)
    assert result.valid, result.reason
    assert len(result.next_times) == (1 if kind == ScheduleKind.ONCE else 3)
    assert all(value > BASE_TIME for value in result.next_times)
