"""Folder signatures include descendants without following symbolic links."""

from pathlib import Path

from bazzite_scheduler.triggers.folder import signature


def test_file_and_link_signatures_use_lstat(tmp_path: Path) -> None:
    file = tmp_path / "photo"
    file.write_bytes(b"hello")
    link = tmp_path / "link"
    link.symlink_to(file)
    for path in (file, link):
        info = path.lstat()
        assert signature(path) == (info.st_size, info.st_mtime_ns)
    before = signature(link)
    file.write_bytes(b"changed")
    assert signature(link) == before


def test_recursive_signature_only_includes_entries_in_the_folder(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "folder"
    sub = folder / "sub"
    sub.mkdir(parents=True)
    file = sub / "photo"
    file.write_bytes(b"hello")
    link = sub / "outside"
    link.symlink_to(tmp_path)
    entries = [path.lstat() for path in (sub, file, link)]
    assert signature(folder) == (
        len(entries),
        sum(info.st_size for info in entries),
        max(folder.stat().st_mtime_ns, *(info.st_mtime_ns for info in entries)),
    )
