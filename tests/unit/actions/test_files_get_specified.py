"""Get Specified Files (spec US1)."""

from pathlib import Path

import pytest

from bazzite_scheduler.actions.files import GET_SPECIFIED
from bazzite_scheduler.engine.contract import ActionError, PathOperation, TouchKind
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def test_input_first_then_picked_without_duplicates(
    work: Path, ctx: FakeRunContext
) -> None:
    a, b, c = (work / n for n in "abc")
    for path in (a, b, c):
        path.write_text(path.name)
    result = call(
        GET_SPECIFIED,
        ctx,
        ItemList.of(Kind.FILE, [str(c), str(a)]),
        items=[str(a), str(b), str(c)],
    )
    assert result == ItemList.of(Kind.FILE, [str(c), str(a), str(b)])


def test_empty_input_and_nothing_picked(ctx: FakeRunContext) -> None:
    assert call(GET_SPECIFIED, ctx, items=[]).values == ()


def test_a_missing_path_fails_naming_it(work: Path, ctx: FakeRunContext) -> None:
    with pytest.raises(ActionError, match=f'"{work / "gone"}" does not exist.'):
        call(GET_SPECIFIED, ctx, items=[str(work / "gone")])


def test_declaration() -> None:
    (field,) = GET_SPECIFIED.settings
    assert field.touch is not None
    assert (field.touch.kind, field.touch.operation) == (
        TouchKind.PATH,
        PathOperation.READ,
    )
    assert GET_SPECIFIED.input_optional and GET_SPECIFIED.provides is Kind.FILE
