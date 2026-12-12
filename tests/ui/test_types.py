import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler.engine.model import WorkflowType
from bazzite_scheduler.ui import types
from tests.unit.builders import make_workflow


def test_types_picker_order() -> None:
    assert [t.type for t in types.TYPES] == [
        WorkflowType.MANUAL,
        WorkflowType.SCHEDULED,
        WorkflowType.EVENT,
        WorkflowType.FOLDER_ACTION,
        WorkflowType.QUICK_ACTION,
        WorkflowType.APPLICATION,
    ]
    assert types.TYPES[0] is types.MANUAL


def test_manual_tile_texts_and_no_header() -> None:
    manual = types.MANUAL
    assert manual.title == "Manual"
    assert manual.tile_summary == "Runs when you press Run or from the command line."
    assert manual.tile_description
    assert manual.icon_name.endswith("-symbolic")
    assert manual.header is None


def test_manual_row_status_is_none() -> None:
    assert types.MANUAL.row_status(make_workflow()) is None
    assert types.type_status(make_workflow()) is None
    assert types.type_title(WorkflowType.MANUAL) == "Manual"
