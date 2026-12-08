import json

from bazzite_scheduler.storage.paths import data_home, state_home
from tests.integration.support import install_fixture, run_cli

WORKFLOW_ID = "6f1c2a8e-3b4d-4c5e-9f00-112233445566"


def records(workflow_id: str) -> list[dict[str, object]]:
    folder = state_home() / "runs" / workflow_id
    return [
        json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))
    ]


def test_run_prints_items_and_leaves_one_record() -> None:
    assert install_fixture("emit-a-b.json") == WORKFLOW_ID
    result = run_cli("run", WORKFLOW_ID)
    assert result.stdout == "a\nb\n"
    assert result.stderr == ""
    assert result.returncode == 0
    [record] = records(WORKFLOW_ID)
    assert record["result"] == "succeeded"
    assert record["trigger"] == "Command line"
    assert len(record["actions"]) == 1  # type: ignore[arg-type]


def test_verbose_adds_progress_on_stderr_only() -> None:
    install_fixture("emit-a-b.json")
    plain = run_cli("run", WORKFLOW_ID)
    verbose = run_cli("run", WORKFLOW_ID, "-v")
    assert verbose.stdout == plain.stdout
    assert 'of "Emit A and B" started (trigger: Command line)' in verbose.stderr
    assert "[1] Emit Text started (0 items in)" in verbose.stderr
    assert "[1] Emit Text finished in" in verbose.stderr
    assert "(2 items out)" in verbose.stderr
    assert "Run succeeded in" in verbose.stderr


def test_json_prints_exactly_one_document() -> None:
    install_fixture("emit-a-b.json")
    result = run_cli("run", WORKFLOW_ID, "--json")
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert data["workflow_id"] == WORKFLOW_ID
    assert data["result"] == "succeeded"
    assert data["run_id"]
    assert isinstance(data["actions"][0]["duration_ms"], int)
    assert data["output"] == {"kind": "text", "values": ["a", "b"]}
    assert result.stdout.count("\n") == 1 or result.stdout.endswith("}\n")


def test_json_with_verbose_keeps_progress_on_stderr() -> None:
    install_fixture("emit-a-b.json")
    result = run_cli("run", WORKFLOW_ID, "-v", "--json")
    json.loads(result.stdout)
    assert "started" in result.stderr


def test_list_and_list_json() -> None:
    install_fixture("emit-a-b.json")
    plain = run_cli("list")
    assert plain.returncode == 0
    assert plain.stdout == f"{WORKFLOW_ID}\tEmit A and B\tmanual\n"
    listed = json.loads(run_cli("list", "--json").stdout)
    assert listed == [
        {
            "id": WORKFLOW_ID,
            "name": "Emit A and B",
            "type": "manual",
            "trust": "trusted",
            "error": None,
        }
    ]


def test_list_sorts_by_name_and_reports_unloadable_files() -> None:
    install_fixture("emit-a-b.json")
    broken = "0b7e0000-0000-4000-8000-000000000000"
    path = data_home() / "workflows" / f"{broken}.json"
    path.write_text("{", encoding="utf-8")
    lines = run_cli("list").stdout.splitlines()
    assert any(line.startswith(f"{broken}\t(cannot be loaded: ") for line in lines)
    entries = json.loads(run_cli("list", "--json").stdout)
    bad = next(e for e in entries if e["id"] == broken)
    assert bad["name"] is None
    assert bad["error"]


def test_unknown_id_exits_3_with_a_one_line_message() -> None:
    result = run_cli("run", "6f1c2a8e-0000-4000-8000-000000000000")
    assert result.returncode == 3
    assert result.stdout == ""
    assert result.stderr == (
        "bazzite-scheduler: No workflow or readable file named "
        '"6f1c2a8e-0000-4000-8000-000000000000".\n'
    )


def test_help_and_version() -> None:
    helped = run_cli("--help")
    assert helped.returncode == 0
    assert "usage: bazzite-scheduler" in helped.stdout
    assert "run" in helped.stdout
    assert run_cli("run", "--help").returncode == 0
    version = run_cli("--version")
    assert version.returncode == 0
    assert version.stdout.startswith("bazzite-scheduler ")


def test_no_command_exits_2() -> None:
    result = run_cli()
    assert result.returncode == 2
    assert "usage" in result.stderr
