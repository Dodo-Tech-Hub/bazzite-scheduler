"""Folder Action ignore rules follow the documented case-sensitive patterns."""

import pytest

from bazzite_scheduler.triggers.folder import is_ignored


@pytest.mark.parametrize(
    "name",
    [
        ".secret",
        "file.part",
        "file.partial",
        "file.crdownload",
        "file.download",
        "file.tmp",
        "file.!qB",
        "file~",
    ],
)
def test_ignored_names_are_included_only_by_request(name: str) -> None:
    assert is_ignored(name)
    assert not is_ignored(name, include_hidden=True)


@pytest.mark.parametrize("name", ["file.PART", "file.part.txt", "report"])
def test_other_names_are_visible(name: str) -> None:
    assert not is_ignored(name)
