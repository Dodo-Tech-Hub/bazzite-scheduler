"""The watcher can find default routes without calling a host command."""

from pathlib import Path

import pytest

from bazzite_scheduler.triggers.probes import default_route_interface

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "proc_net"


@pytest.mark.parametrize(
    ("fixture", "interface"),
    [
        ("ethernet", "eth0"),
        ("wifi", "wlan0"),
        ("no_default", None),
        ("ipv6_only", "eth0"),
    ],
)
def test_default_route(fixture: str, interface: str | None) -> None:
    assert default_route_interface(FIXTURES / fixture) == interface


def test_ignores_bad_routes_and_prefers_the_lowest_metric(tmp_path: Path) -> None:
    (tmp_path / "route").write_text(
        "eth0 00000000 00000000 0001 0 0 200 00000000\n"
        "eth1 00000000 00000000 0001 0 0 100 00000000\n"
        "eth2 00000000 00000000 0201 0 0 1 00000000\n"
        "lo 00000000 00000000 0001 0 0 1 00000000\n"
        "eth3 00000000 00000000 0001 0 0 broken 00000000\n",
        encoding="ascii",
    )

    assert default_route_interface(tmp_path) == "eth1"


def test_missing_route_files_mean_no_default_route(tmp_path: Path) -> None:
    assert default_route_interface(tmp_path) is None
