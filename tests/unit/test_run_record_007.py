"""Spec 007 Event records use the shipped schema and round-trip through storage."""

import json
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Reason, Trigger
from bazzite_scheduler.storage import schema
from bazzite_scheduler.storage.runs import record_from_dict, record_to_dict

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "runs" / "v1"


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("event_run", None),
        ("skipped_conditions_not_met", Reason.CONDITIONS_NOT_MET),
        ("skipped_by_you", Reason.SKIPPED_BY_YOU),
        ("skipped_no_answer", Reason.NO_ANSWER),
    ],
)
def test_event_record(name: str, reason: Reason | None) -> None:
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    assert schema.validate(data, schema.load_packaged("run-record-v1")) is None

    record = record_from_dict(data)
    assert record.trigger is Trigger.EVENT
    assert record.event == "Charger connected"
    assert record.reason is reason
    assert record_to_dict(record) == data


def test_on_battery_is_no_longer_a_valid_reason() -> None:
    data = json.loads(
        (FIXTURES / "skipped_conditions_not_met.json").read_text(encoding="utf-8")
    )
    data["reason"] = "on_battery"

    assert schema.validate(data, schema.load_packaged("run-record-v1")) is not None
