import pytest

from bazzite_scheduler.triggers.schedule import ScheduleKind
from bazzite_scheduler.triggers.units import is_owned_name, unit_names

ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
PREFIX = f"bazzite-scheduler-{ID}"


@pytest.mark.parametrize("kind", ScheduleKind)
def test_unit_names(kind: ScheduleKind) -> None:
    service = f"{PREFIX}.service"
    expected = (
        (service,) if kind == ScheduleKind.AT_LOGIN else (service, f"{PREFIX}.timer")
    )
    assert unit_names(ID, kind) == expected
    assert all(is_owned_name(name) for name in expected)


@pytest.mark.parametrize(
    "name",
    [
        f"{PREFIX}.desktop",
        f"{PREFIX}.path\n",
        f"../{PREFIX}.service",
        "bazzite-scheduler-backup.service",
    ],
)
def test_non_unit_names_are_rejected(name: str) -> None:
    assert not is_owned_name(name)


def test_path_name_is_owned() -> None:
    assert is_owned_name(f"{PREFIX}.path")
