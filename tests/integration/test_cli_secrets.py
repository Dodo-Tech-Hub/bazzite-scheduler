"""Secrets never leak (spec US3.7, US3.8, SC-005)."""

import json
from pathlib import Path

from bazzite_scheduler.storage.paths import state_home
from tests.integration.support import FIXTURES, install_data, install_fixture, run_cli


def test_secret_value_appears_nowhere() -> None:
    workflow = install_fixture("secret-arg.json")
    result = run_cli("run", workflow, "-v", "--json")
    assert result.returncode == 0, result.stderr
    assert "s3cr3t" not in result.stdout and "s3cr3t" not in result.stderr
    assert "[hidden]" in result.stderr
    document = json.loads(result.stdout)
    assert any("[hidden]" in entry["message"] for entry in document["log"])
    files = [p for p in state_home().rglob("*") if p.is_file()]
    assert files
    for path in files:
        assert "s3cr3t" not in path.read_text(errors="replace"), path


def test_semicolon_value_is_one_argument_and_runs_nothing(tmp_path: Path) -> None:
    marker = tmp_path / "marker"
    data = json.loads((FIXTURES / "v1" / "env-passthrough.json").read_text())
    data["variables"] = [{"name": "v", "value": f"; touch {marker}", "secret": False}]
    data["actions"][0]["settings"] = {
        "program": "printf",
        "arguments": ["%s\\n", "${v}"],
    }
    result = run_cli("run", install_data(data))
    assert result.stdout == f"; touch {marker}\n"
    assert not marker.exists()
