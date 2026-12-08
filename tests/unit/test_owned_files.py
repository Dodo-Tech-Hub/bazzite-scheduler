"""The ownership rule for files outside the app's data (research R24)."""

from pathlib import Path

from bazzite_scheduler.storage.owned_files import MAX_READ, marker_line, owner_of

ID = "6f1c2a8e-3b4d-4c5e-9f00-112233445566"
OTHER = "0b7e1c2a-3b4d-4c5e-9f00-112233445566"


def test_marker_line_text() -> None:
    assert marker_line(ID) == (
        f"# Managed by Bazzite Scheduler for workflow {ID}. "
        "Do not edit: the app rewrites this file."
    )


def test_marker_on_line_one(tmp_path: Path) -> None:
    path = tmp_path / "entry.desktop"
    path.write_text(f"{marker_line(ID)}\n[Desktop Entry]\n")
    assert owner_of(path) == ID


def test_marker_on_line_two_after_a_shebang(tmp_path: Path) -> None:
    path = tmp_path / "script"
    path.write_text(f"#!/bin/sh\n{marker_line(ID)}\nexec true\n")
    assert owner_of(path) == ID
    path.write_text(f"#!/bin/sh\necho hi\n{marker_line(ID)}\n")
    assert owner_of(path) is None


def test_not_owned(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.write_text("[Unit]\n")
    assert owner_of(plain) is None
    assert owner_of(tmp_path / "missing") is None
    assert owner_of(tmp_path) is None  # a directory
    bad = tmp_path / "bad"
    bad.write_text(marker_line("not-a-uuid") + "\n")
    assert owner_of(bad) is None
    edited = tmp_path / "edited"
    edited.write_text(marker_line(ID) + " Edited.\n")
    assert owner_of(edited) is None


def test_symbolic_link_is_never_owned(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.write_text(marker_line(ID) + "\n")
    link = tmp_path / "link"
    link.symlink_to(real)
    assert owner_of(real) == ID
    assert owner_of(link) is None


def test_name_with_a_different_id_is_not_owned(tmp_path: Path) -> None:
    path = tmp_path / f"bazzite-scheduler-{OTHER}.service"
    path.write_text(marker_line(ID) + "\n")
    assert owner_of(path) is None
    ok = tmp_path / f"bazzite-scheduler-{ID}.timer"
    ok.write_text(marker_line(ID) + "\n")
    assert owner_of(ok) == ID


def test_reads_at_most_64_kib(tmp_path: Path) -> None:
    path = tmp_path / "big"
    path.write_text("x" * (MAX_READ + 10) + "\n" + marker_line(ID) + "\n")
    assert owner_of(path) is None
    path.write_text(marker_line(ID) + "\n" + "x" * 1_000_000)
    assert owner_of(path) == ID
