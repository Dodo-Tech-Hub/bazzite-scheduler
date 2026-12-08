"""Set Value of Variable (spec US5)."""

from bazzite_scheduler.actions.variables import SET
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def test_stores_the_whole_list_and_passes_input_on(ctx: FakeRunContext) -> None:
    given = ItemList.of(Kind.FILE, ["/a", "/b"])
    assert call(SET, ctx, given, variable="files") == given
    assert ctx.variables["files"].items == given
    assert ctx.variables["files"].text == "/a\n/b"


def test_empty_input_stores_an_empty_value(ctx: FakeRunContext) -> None:
    assert call(SET, ctx, variable="v").values == ()
    assert ctx.variables["v"].text == ""
