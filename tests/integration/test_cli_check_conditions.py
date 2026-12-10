"""Manual runs apply configured conditions only when requested."""

import json

from tests.integration.support import FIXTURES, install_data, install_fixture, run_cli


def test_unmet_condition_skips_the_workflow() -> None:
    document = json.loads(
        (FIXTURES / "v1" / "scheduled_with_conditions.json").read_text(encoding="utf-8")
    )
    document["trigger"]["conditions"] = [{"kind": "gaming_mode"}]
    workflow_id = install_data(document)
    env = {"XDG_CURRENT_DESKTOP": "GNOME"}

    skipped = run_cli("run", workflow_id, "--check-conditions", "--json", env=env)
    assert skipped.returncode == 0
    result = json.loads(skipped.stdout)
    assert result["result"] == "skipped"
    assert result["reason"] == "conditions_not_met"
    assert "Conditions not met: In Gaming Mode" in skipped.stderr

    manual = run_cli("run", workflow_id, "--json", env=env)
    assert manual.returncode == 0
    assert json.loads(manual.stdout)["result"] == "succeeded"


def test_check_conditions_with_none_runs_as_usual() -> None:
    workflow_id = install_fixture("emit-a-b.json")
    result = run_cli("run", workflow_id, "--check-conditions")

    assert result.returncode == 0
    assert result.stdout == "a\nb\n"
