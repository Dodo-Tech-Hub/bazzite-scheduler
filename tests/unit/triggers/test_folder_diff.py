"""New Folder Action candidates are tracked by name."""

import json

from bazzite_scheduler.triggers.folder import new_names


def test_diff_excludes_remembered_and_ignored_names() -> None:
    remembered = {"a", "b"}
    present = {"b", "c", "c.part", ".x", "d~"}

    assert new_names(present, remembered) == {"c"}
    assert new_names(present, remembered, include_hidden=True) == {
        "c",
        "c.part",
        ".x",
        "d~",
    }
    assert remembered == {"a", "b"}


def test_rename_and_readded_name_are_new() -> None:
    remembered = {"b"}
    assert new_names({"b2"}, remembered) == {"b2"}
    remembered.intersection_update({"b2"})
    assert new_names({"b", "b2"}, remembered) == {"b", "b2"}


def test_surrogate_escaped_names_are_preserved() -> None:
    name = "file\udcff.txt"
    candidates = new_names({name}, set())
    assert json.loads(json.dumps(sorted(candidates))) == [name]
