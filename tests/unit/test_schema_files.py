"""The packaged schemas are the contract files, and every fixture validates (SC-003)."""

import json
from pathlib import Path

import pytest

from bazzite_scheduler.storage import schema
from tests.integration.support import FIXTURES

ROOT = Path(__file__).resolve().parents[2]
PACKAGED = ROOT / "src" / "bazzite_scheduler" / "storage" / "schemas"
CONTRACTS = {
    "folder-state": ROOT / "specs" / "005-folder-actions" / "contracts",
    "run-record": ROOT / "specs" / "001-workflow-core" / "contracts",
    "workflow": ROOT / "specs" / "001-workflow-core" / "contracts",
}


@pytest.mark.parametrize("name", CONTRACTS)
def test_packaged_schema_equals_the_contract(name: str) -> None:
    assert (PACKAGED / f"{name}-v1.schema.json").read_bytes() == (
        CONTRACTS[name] / f"{name}.schema.json"
    ).read_bytes()


def test_every_packaged_schema_has_a_contract() -> None:
    assert {p.name for p in PACKAGED.glob("*.schema.json")} == {
        f"{name}-v1.schema.json" for name in CONTRACTS
    }


@pytest.mark.parametrize(
    "path", sorted((FIXTURES / "v1").glob("*.json")), ids=lambda p: p.name
)
def test_every_v1_fixture_validates(path: Path) -> None:
    data = json.loads(path.read_text())
    assert schema.validate(data, schema.load_packaged("workflow-v1")) is None


def test_the_validator_supports_every_keyword_the_schemas_use() -> None:
    for name in CONTRACTS:
        assert schema.unsupported_keywords(schema.load_packaged(f"{name}-v1")) == []
