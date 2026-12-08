"""SC-007: stopping a long copy or archive leaves no partial item."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.integration.support import install_fixture_for_home

IDS = {
    "stop-copy.json": "c3d4e5f6-0002-4000-8000-000000000003",
    "stop-archive.json": "c3d4e5f6-0002-4000-8000-000000000004",
}


@pytest.mark.parametrize("fixture", sorted(IDS))
def test_stop_exits_4_within_two_seconds_and_leaves_no_partial_item(
    fixture: str,
) -> None:
    home = Path(os.environ["HOME"])
    with open(home / "big.bin", "wb") as big:
        big.truncate(2 * 1024**3)  # sparse, so it costs no disk
    install_fixture_for_home(fixture, "002")
    process = subprocess.Popen(
        [sys.executable, "-m", "bazzite_scheduler", "run", IDS[fixture]],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(1)
    begun = time.monotonic()
    process.send_signal(signal.SIGTERM)
    process.communicate(timeout=10)
    assert process.returncode == 4
    assert time.monotonic() - begun < 2
    leftovers = [p for p in home.rglob("*") if p.name != "big.bin" and p.is_file()]
    assert leftovers == []
