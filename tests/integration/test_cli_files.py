"""Files and migration safety through the command line (quickstart A5, spec edge case 12)."""

import hashlib
import json
from pathlib import Path

from bazzite_scheduler.storage.paths import data_home, state_home
from tests.integration.support import FIXTURES, install_fixture, run_cli


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_invalid_fixtures_exit_3_and_stay_unchanged() -> None:
    expected = {
        "not-json.json": "This workflow file is not valid: Line 4, column 20:",
        "unknown-field.json": "This workflow file is not valid: the file: has an unknown field 'colour'.",
        "newer-version.json": "This workflow was made by a newer version of Bazzite Scheduler.",
        "bad-id.json": "This workflow file is not valid: id:",
    }
    for name, message in expected.items():
        path = FIXTURES / "invalid" / name
        before = digest(path)
        result = run_cli("run", str(path))
        assert result.returncode == 3, name
        assert result.stdout == ""
        assert result.stderr.startswith(f"bazzite-scheduler: {message}"), result.stderr
        assert digest(path) == before


def test_unknown_action_is_listed_and_run_exits_3() -> None:
    workflow_id = install_fixture("unknown-action.json")
    listing = run_cli("list")
    assert workflow_id in listing.stdout and "cannot be loaded" not in listing.stdout
    result = run_cli("run", workflow_id, "--json")
    assert result.returncode == 3
    record = json.loads(result.stdout)
    assert (record["result"], record["reason"]) == ("failed", "not_valid")


def test_a_stored_unloadable_file_still_writes_a_cannot_load_record() -> None:
    workflow_id = "c3d4e5f6-0001-4000-8000-000000000001"
    target = data_home() / "workflows"
    target.mkdir(parents=True, exist_ok=True)
    stored = target / f"{workflow_id}.json"
    stored.write_text((FIXTURES / "invalid" / "not-json.json").read_text())
    before = digest(stored)
    result = run_cli("run", workflow_id)
    assert result.returncode == 3
    runs = list((state_home() / "runs" / workflow_id).glob("*.json"))
    assert len(runs) == 1
    record = json.loads(runs[0].read_text())
    assert (record["result"], record["reason"]) == ("failed", "cannot_load")
    assert digest(stored) == before
