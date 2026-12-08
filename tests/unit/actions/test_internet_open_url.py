"""Open URL (spec US3)."""

import pytest

from bazzite_scheduler.actions.internet import OPEN_URL
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.host.bridge import HostResult
from tests.unit.actions.conftest import HOSTILE_VALUES, FakeRunContext, call


def urls(*values: str) -> ItemList:
    return ItemList.of(Kind.URL, list(values))


def test_input_addresses_open_before_setting_addresses(ctx: FakeRunContext) -> None:
    given = urls("https://a.example")
    assert call(OPEN_URL, ctx, given, addresses=["steam://store/1"]) == given
    assert [(c.program, c.args, c.in_app) for c in ctx.host_calls] == [
        ("gio", ("open", "https://a.example"), True),
        ("gio", ("open", "steam://store/1"), True),
    ]


@pytest.mark.parametrize(
    "address", ["file:///etc/passwd", "ftp://x", "javascript:alert(1)", "no scheme", ""]
)
def test_other_schemes_fail_before_anything_opens(
    ctx: FakeRunContext, address: str
) -> None:
    with pytest.raises(ActionError, match="Only https, http, and steam"):
        call(OPEN_URL, ctx, urls("https://ok.example"), addresses=[address])
    assert not ctx.host_calls


def test_nothing_to_open_does_nothing(ctx: FakeRunContext) -> None:
    ctx.desktop_available = False
    assert call(OPEN_URL, ctx).values == ()
    assert not ctx.host_calls


def test_no_desktop_fails_plainly(ctx: FakeRunContext) -> None:
    ctx.desktop_available = False
    with pytest.raises(
        ActionError,
        match=r"No desktop session is open, so the address cannot be opened\.",
    ):
        call(OPEN_URL, ctx, addresses=["https://a.example"])


def test_a_failed_open_fails(ctx: FakeRunContext) -> None:
    ctx.host_handler = lambda _: HostResult(1, "", "")
    with pytest.raises(ActionError, match=r"a\.example"):
        call(OPEN_URL, ctx, addresses=["https://a.example"])


@pytest.mark.parametrize("value", HOSTILE_VALUES)
def test_hostile_urls_stay_one_argument(ctx: FakeRunContext, value: str) -> None:
    address = f"https://x.example/?q={value}"
    call(OPEN_URL, ctx, addresses=[address])
    assert ctx.host_calls[0].args == ("open", address)
