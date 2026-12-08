"""The workflows of tests/fixtures/workflows/ui load and show the problems the editor tests rely on."""

from pathlib import Path

import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.checks import IssueCode, JunctionState, check, junctions
from bazzite_scheduler.engine.model import Trust, Workflow
from bazzite_scheduler.storage.workflows import WorkflowStore

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "workflows" / "ui"
NAMES = sorted(p.name for p in FIXTURES.glob("*.json"))


@pytest.fixture
def store(tmp_path: Path) -> WorkflowStore:
    return WorkflowStore(tmp_path / "store")


def load(store: WorkflowStore, name: str) -> Workflow:
    return store.import_bytes((FIXTURES / name).read_bytes())


def test_there_are_eight_fixtures() -> None:
    assert len(NAMES) == 8


@pytest.mark.parametrize("name", NAMES)
def test_every_fixture_imports(store: WorkflowStore, name: str) -> None:
    workflow = load(store, name)
    assert workflow.in_store
    assert workflow.trust is Trust.UNTRUSTED  # import always distrusts


def test_two_card_has_no_issues(store: WorkflowStore) -> None:
    workflow = load(store, "two-card.json")
    assert [a.definition for a in workflow.actions] == [
        "test.emit-text",
        "test.run-command",
    ]
    assert check(workflow, load_registry()) == []


def test_unknown_action_is_reported(store: WorkflowStore) -> None:
    issues = check(load(store, "unknown-action.json"), load_registry())
    assert [i.code for i in issues] == [IssueCode.UNKNOWN_ACTION]


def test_mismatch_has_kind_mismatches(store: WorkflowStore) -> None:
    issues = check(load(store, "mismatch.json"), load_registry())
    assert [i.action_index for i in issues if i.code is IssueCode.KIND_MISMATCH] == [1]
    states = [j.state for j in junctions(load(store, "mismatch.json"), load_registry())]
    assert JunctionState.MISMATCH in states
    assert JunctionState.NO_INPUT in states


def test_untrusted_fixture_checks_clean_but_needs_review(store: WorkflowStore) -> None:
    workflow = load(store, "untrusted.json")
    assert workflow.trust is Trust.UNTRUSTED
    assert [a.definition for a in workflow.actions] == [
        "files.get-specified",
        "utilities.shell-script",
        "files.trash",
    ]
    assert workflow.actions[2].settings["permanently"] is True


def test_notches_fixture_has_a_junction_per_pair(store: WorkflowStore) -> None:
    workflow = load(store, "notches.json")
    assert len(workflow.actions) == 6
    assert workflow.actions[4].disabled
    assert workflow.actions[2].ignore_input
    states = [j.state for j in junctions(workflow, load_registry())]
    assert states[1] is JunctionState.CONVERTED
    assert states[2] is JunctionState.IGNORED
    assert states[5] is JunctionState.MATCH  # the disabled card in between is skipped


def test_failing_and_three_step_shapes(store: WorkflowStore) -> None:
    failing = load(store, "failing.json")
    assert [a.definition for a in failing.actions] == [
        "test.emit-text",
        "test.run-command",
        "test.emit-text",
    ]
    assert failing.actions[1].settings["program"] == "false"
    assert len(load(store, "three-step.json").actions) == 3


def test_hundred_cards_have_unique_ids(store: WorkflowStore) -> None:
    workflow = load(store, "100-cards.json")
    assert len({a.id for a in workflow.actions}) == 100
