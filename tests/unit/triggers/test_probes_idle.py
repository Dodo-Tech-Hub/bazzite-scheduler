"""Desktop idle replies and unavailable host services."""

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers.probes import idle_inhibited, idle_ms
from tests.unit.triggers.fakes import FakeBridge

BASE = ("gdbus", "call", "--session", "--dest")
GNOME = (
    *BASE,
    "org.gnome.Mutter.IdleMonitor",
    "--object-path",
    "/org/gnome/Mutter/IdleMonitor/Core",
    "--method",
    "org.gnome.Mutter.IdleMonitor.GetIdletime",
)
KDE = (
    *BASE,
    "org.freedesktop.ScreenSaver",
    "--object-path",
    "/ScreenSaver",
    "--method",
    "org.freedesktop.ScreenSaver.GetSessionIdleTime",
)
INHIBITED = (
    *BASE,
    "org.gnome.SessionManager",
    "--object-path",
    "/org/gnome/SessionManager",
    "--method",
    "org.gnome.SessionManager.IsInhibited",
    "8",
)
KDE_INHIBITED = (
    *BASE,
    "org.freedesktop.PowerManagement.Inhibit",
    "--object-path",
    "/org/freedesktop/PowerManagement/Inhibit",
    "--method",
    "org.freedesktop.PowerManagement.Inhibit.HasInhibit",
)


@pytest.mark.parametrize(
    ("source", "argv", "reply"),
    [("gnome", GNOME, "(uint64 72500,)"), ("kde", KDE, "(uint32 72500,)")],
)
def test_idle_reply(
    monkeypatch: pytest.MonkeyPatch, source: str, argv: tuple[str, ...], reply: str
) -> None:
    monkeypatch.setattr(
        bridge, "run", FakeBridge({argv: bridge.HostResult(0, reply, "")})
    )
    assert idle_ms(source) == 72500


def test_idle_inhibitor_and_missing_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeBridge(
        {
            INHIBITED: bridge.HostResult(0, "(true,)", ""),
            GNOME: bridge.HostUnreachable(),
        }
    )
    monkeypatch.setattr(bridge, "run", fake)
    assert idle_inhibited("gnome") is True
    assert idle_ms("gnome") is None
    assert idle_ms("none") is None
    assert idle_inhibited("none") is None
    assert len(fake.calls) == 2


@pytest.mark.parametrize(
    ("reply", "expected"), [("(true,)", True), ("(false,)", False)]
)
def test_kde_inhibitor_reply(
    monkeypatch: pytest.MonkeyPatch, reply: str, expected: bool
) -> None:
    monkeypatch.setattr(
        bridge, "run", FakeBridge({KDE_INHIBITED: bridge.HostResult(0, reply, "")})
    )
    assert idle_inhibited("kde") is expected


def test_idle_inhibitor_host_error_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        bridge, "run", FakeBridge({INHIBITED: bridge.HostUnreachable()})
    )
    assert idle_inhibited("gnome") is None
