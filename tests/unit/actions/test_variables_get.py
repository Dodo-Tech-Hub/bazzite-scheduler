"""Get Value of Variable (spec US5)."""

import pytest

from bazzite_scheduler.actions.variables import GET
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def test_gives_the_stored_items_with_their_kind(ctx: FakeRunContext) -> None:
    ctx.set_variable("v", ItemList.of(Kind.FILE, ["/a"]))
    assert call(
        GET, ctx, ItemList.of(Kind.TEXT, ["ignored"]), variable="v"
    ) == ItemList.of(Kind.FILE, ["/a"])


def test_a_text_only_variable_gives_one_text_item(ctx: FakeRunContext) -> None:
    ctx.set_variable("v", "hello")
    assert call(GET, ctx, variable="v") == ItemList.of(Kind.TEXT, ["hello"])


def test_an_empty_variable_fails_naming_it(ctx: FakeRunContext) -> None:
    ctx.set_variable("v", ItemList.empty())
    with pytest.raises(ActionError, match=r'The variable "v" has no value\.'):
        call(GET, ctx, variable="v")


def test_add_to_input_appends(ctx: FakeRunContext) -> None:
    ctx.set_variable("v", ItemList.of(Kind.FILE, ["/b"]))
    result = call(
        GET, ctx, ItemList.of(Kind.FILE, ["/a"]), variable="v", add_to_input=True
    )
    assert result == ItemList.of(Kind.FILE, ["/a", "/b"])


def test_file_with_text_becomes_text(ctx: FakeRunContext) -> None:
    ctx.set_variable("v", ItemList.of(Kind.TEXT, ["t"]))
    result = call(
        GET, ctx, ItemList.of(Kind.FILE, ["/a"]), variable="v", add_to_input=True
    )
    assert result == ItemList.of(Kind.TEXT, ["/a", "t"])


def test_file_with_url_fails_naming_both_kinds(ctx: FakeRunContext) -> None:
    ctx.set_variable("v", ItemList.of(Kind.URL, ["https://x.example"]))
    with pytest.raises(ActionError, match="file and url"):
        call(GET, ctx, ItemList.of(Kind.FILE, ["/a"]), variable="v", add_to_input=True)


def test_an_empty_input_adds_nothing_to_complain_about(ctx: FakeRunContext) -> None:
    ctx.set_variable("v", ItemList.of(Kind.URL, ["https://x.example"]))
    assert call(GET, ctx, variable="v", add_to_input=True) == ItemList.of(
        Kind.URL, ["https://x.example"]
    )
