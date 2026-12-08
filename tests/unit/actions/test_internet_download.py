"""Download URLs with `http.client` mocked (spec US4)."""

import http.client
import io
import ssl
from collections.abc import Callable
from email.message import Message
from pathlib import Path

import pytest

from bazzite_scheduler.actions import internet
from bazzite_scheduler.actions.internet import DOWNLOAD
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call

SEEN: list[tuple[str, int | None, str, dict[str, str], object]] = []


class FakeResponse:
    def __init__(
        self, status: int, body: bytes = b"", headers: dict[str, str] | None = None
    ) -> None:
        self.status = status
        self.body = io.BytesIO(body)
        self.headers = Message()
        for key, value in (headers or {}).items():
            self.headers[key] = value

    def getheader(self, name: str) -> str | None:
        return self.headers.get(name)

    def read(self, size: int = -1) -> bytes:
        return self.body.read(size)


class FakeConnection:
    script: Callable[[str, str], FakeResponse]

    def __init__(
        self,
        host: str,
        port: int | None = None,
        *,
        context: object = None,
        timeout: float = 0,
    ) -> None:
        self.host, self.port, self.context, self.sock = host, port, context, None
        self.target = ""

    def request(
        self, method: str, target: str, headers: dict[str, str] | None = None
    ) -> None:
        self.target = target
        SEEN.append((self.host, self.port, target, dict(headers or {}), self.context))

    def getresponse(self) -> FakeResponse:
        return type(self).script(self.host, self.target)

    def close(self) -> None:
        pass


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> type[FakeConnection]:
    SEEN.clear()
    monkeypatch.setattr(http.client, "HTTPSConnection", FakeConnection)
    return FakeConnection


def urls(*values: str) -> ItemList:
    return ItemList.of(Kind.URL, list(values))


def test_downloads_with_a_verified_context_and_only_the_generic_user_agent(
    web: type[FakeConnection], work: Path, ctx: FakeRunContext
) -> None:
    web.script = lambda host, target: FakeResponse(200, b"data")
    result = call(
        DOWNLOAD,
        ctx,
        urls("https://example.com/files/a%20b.txt?x=1"),
        save_in=str(work),
    )
    assert result == ItemList.of(Kind.FILE, [str(work / "a b.txt")])
    assert (work / "a b.txt").read_bytes() == b"data"
    [(host, _, target, headers, context)] = SEEN
    assert (host, target) == ("example.com", "/files/a%20b.txt?x=1")
    assert list(headers) == ["User-Agent"] and headers["User-Agent"].startswith(
        "BazziteScheduler/"
    )
    assert (
        isinstance(context, ssl.SSLContext) and context.verify_mode is ssl.CERT_REQUIRED
    )


def test_http_is_refused_and_so_is_a_redirect_to_it(
    web: type[FakeConnection], work: Path, ctx: FakeRunContext
) -> None:
    with pytest.raises(
        ActionError,
        match=r"Only https:// addresses can be downloaded: \"http://x\.example/\"",
    ):
        call(DOWNLOAD, ctx, urls("http://x.example/"), save_in=str(work))
    web.script = lambda host, target: FakeResponse(
        302, headers={"Location": "http://evil.example/f"}
    )
    with pytest.raises(ActionError, match="Only https://"):
        call(DOWNLOAD, ctx, urls("https://x.example/"), save_in=str(work))
    web.script = lambda host, target: FakeResponse(
        302, headers={"Location": "file:///etc/passwd"}
    )
    with pytest.raises(ActionError, match="Only https://"):
        call(DOWNLOAD, ctx, urls("https://x.example/"), save_in=str(work))


def test_relative_redirects_are_followed_up_to_ten(
    web: type[FakeConnection], work: Path, ctx: FakeRunContext
) -> None:
    web.script = lambda host, target: (
        FakeResponse(200, b"ok")
        if target == "/final"
        else FakeResponse(301, headers={"Location": "/final"})
    )
    call(DOWNLOAD, ctx, urls("https://x.example/start"), save_in=str(work))
    assert (work / "final").read_bytes() == b"ok"
    web.script = lambda host, target: FakeResponse(302, headers={"Location": "/again"})
    with pytest.raises(ActionError, match="redirected too many times"):
        call(DOWNLOAD, ctx, urls("https://x.example/"), save_in=str(work))
    assert sum(1 for s in SEEN if s[2] == "/again") <= 11


def test_a_status_other_than_200_names_the_address_and_status(
    web: type[FakeConnection], work: Path, ctx: FakeRunContext
) -> None:
    web.script = lambda host, target: FakeResponse(404)
    with pytest.raises(
        ActionError, match=r'"https://x\.example/a" answered with status 404\.'
    ):
        call(DOWNLOAD, ctx, urls("https://x.example/a"), save_in=str(work))


@pytest.mark.parametrize(
    ("address", "headers", "name"),
    [
        ("https://x.example/", {}, "download"),
        ("https://x.example/a/..", {}, "download"),
        ("https://x.example/dir/", {}, "download"),
        (
            "https://x.example/f",
            {"Content-Disposition": 'attachment; filename="../../etc/pw.txt"'},
            "pw.txt",
        ),
        (
            "https://x.example/f",
            {"Content-Disposition": 'attachment; filename="r.zip"'},
            "r.zip",
        ),
    ],
)
def test_the_name_is_reduced_to_a_base_name(
    web: type[FakeConnection],
    work: Path,
    ctx: FakeRunContext,
    address: str,
    headers: dict[str, str],
    name: str,
) -> None:
    web.script = lambda host, target: FakeResponse(200, b"x", headers)
    call(DOWNLOAD, ctx, urls(address), save_in=str(work))
    assert [p.name for p in work.iterdir()] == [name]


def test_every_if_exists_choice(
    web: type[FakeConnection], work: Path, ctx: FakeRunContext
) -> None:
    web.script = lambda host, target: FakeResponse(200, b"new")
    (work / "f").write_bytes(b"old")
    base = {"save_in": str(work)}
    address = urls("https://x.example/f")
    assert call(DOWNLOAD, ctx, address, **base).values == (str(work / "f (2)"),)
    assert call(DOWNLOAD, ctx, address, if_exists="skip", **base).values == ()
    with pytest.raises(ActionError, match="already exists"):
        call(DOWNLOAD, ctx, address, if_exists="fail", **base)
    call(DOWNLOAD, ctx, address, if_exists="replace", **base)
    assert (work / "f").read_bytes() == b"new"


def test_a_stop_removes_the_partial_file(
    web: type[FakeConnection], work: Path, ctx: FakeRunContext
) -> None:
    web.script = lambda host, target: FakeResponse(200, b"x" * 200_000)
    polls: list[int] = []

    def stop_soon() -> None:
        polls.append(1)
        if len(polls) > 1:
            ctx.stop.set()

    ctx.on_stop_poll = stop_soon
    with pytest.raises(ActionError, match="stopped"):
        call(DOWNLOAD, ctx, urls("https://x.example/f"), save_in=str(work))
    assert list(work.iterdir()) == []


def test_a_progress_line_every_10_mb(
    web: type[FakeConnection],
    work: Path,
    ctx: FakeRunContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(internet, "PROGRESS", 100_000)
    web.script = lambda host, target: FakeResponse(200, b"x" * 250_000)
    call(DOWNLOAD, ctx, urls("https://x.example/big"), save_in=str(work))
    assert sum("so far" in m for m in ctx.messages()) == 2
