import os
from pathlib import Path

from tests.integration.support import install_fixture, run_cli

EMPTY_ID = "3c9e7d10-5a2b-4f6e-8d11-0a1b2c3d4e5f"


def test_repeated_i_options_become_text_items_in_order() -> None:
    install_fixture("empty.json")
    result = run_cli("run", EMPTY_ID, "-i", "one", "-i", "two words")
    assert result.returncode == 0
    assert result.stdout == "one\ntwo words\n"


def test_i_dash_reads_stdin_lines() -> None:
    install_fixture("empty.json")
    result = run_cli("run", EMPTY_ID, "-i", "-", stdin="a\nb\n")
    assert result.stdout == "a\nb\n"
    result = run_cli("run", EMPTY_ID, "-i", "-", stdin="a\nb")
    assert result.stdout == "a\nb\n"


def test_empty_stdin_gives_an_empty_list() -> None:
    install_fixture("empty.json")
    result = run_cli("run", EMPTY_ID, "-i", "-", stdin="")
    assert result.returncode == 0
    assert result.stdout == ""


def test_i_dash_twice_is_a_usage_error() -> None:
    install_fixture("empty.json")
    result = run_cli("run", EMPTY_ID, "-i", "-", "-i", "-", stdin="a\n")
    assert result.returncode == 2


def test_arguments_after_dashes_become_file_items(tmp_path: Path) -> None:
    install_fixture("empty.json")
    result = run_cli("run", EMPTY_ID, "--", "/etc/hostname", "relative.txt", "-v")
    assert result.returncode == 0
    lines = result.stdout.splitlines()
    assert lines[0] == "/etc/hostname"
    assert lines[1] == os.path.join(os.getcwd(), "relative.txt")
    assert lines[2] == os.path.join(os.getcwd(), "-v")


def test_i_together_with_dashes_is_a_usage_error() -> None:
    install_fixture("empty.json")
    result = run_cli("run", EMPTY_ID, "-i", "x", "--", "/a")
    assert result.returncode == 2
    assert result.stdout == ""
    assert "-i" in result.stderr
