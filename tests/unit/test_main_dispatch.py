import subprocess
import sys
import types
from collections.abc import Sequence

import pytest

from bazzite_scheduler import __main__ as entry


def run_main(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> int:
    monkeypatch.setattr(sys, "argv", ["bazzite-scheduler", *argv])
    with pytest.raises(SystemExit) as raised:
        entry.main()
    code = raised.value.code
    assert isinstance(code, int)
    return code


def fake_ui(monkeypatch: pytest.MonkeyPatch, calls: list[Sequence[str]]) -> None:
    module = types.ModuleType("bazzite_scheduler.ui.app")

    def main(argv: Sequence[str] = ()) -> int:
        calls.append(list(argv))
        return 7

    module.main = main  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "bazzite_scheduler.ui.app", module)


def test_no_command_starts_the_ui(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Sequence[str]] = []
    fake_ui(monkeypatch, calls)
    assert run_main(monkeypatch, []) == 7
    assert calls == [[]]


def test_gapplication_arguments_go_to_the_ui(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Sequence[str]] = []
    fake_ui(monkeypatch, calls)
    assert run_main(monkeypatch, ["--gapplication-service"]) == 7
    assert calls == [["--gapplication-service"]]


def test_a_command_goes_to_the_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Sequence[str]] = []
    fake_ui(monkeypatch, calls)
    seen: list[list[str]] = []

    def cli_main(argv: list[str]) -> int:
        seen.append(argv)
        return 4

    monkeypatch.setattr(entry, "cli_main", cli_main)
    assert run_main(monkeypatch, ["list"]) == 4
    assert seen == [["list"]]
    assert calls == []


def test_missing_gtk_falls_back_to_usage(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(sys.modules, "bazzite_scheduler.ui.app", None)
    assert run_main(monkeypatch, []) == 2
    assert "usage" in capsys.readouterr().err.lower()


def test_importing_main_does_not_import_gi() -> None:
    code = (
        "import sys, bazzite_scheduler.__main__; "
        "sys.exit('gi' in sys.modules or 'bazzite_scheduler.ui.app' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603
