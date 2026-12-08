"""Rename Files (spec US2)."""

from pathlib import Path

import pytest

from bazzite_scheduler.actions.files import RENAME
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from tests.unit.actions.conftest import FakeRunContext, call


def make(work: Path, *names: str) -> ItemList:
    for name in names:
        (work / name).write_text(name)
    return ItemList.of(Kind.FILE, [str(work / n) for n in names])


def names(result: ItemList) -> list[str]:
    return [Path(v).name for v in result.values]


def test_add_text_changes_the_stem_and_keeps_the_extension(
    work: Path, ctx: FakeRunContext
) -> None:
    items = make(work, "a.tar.gz", "b.txt")
    after = call(RENAME, ctx, items, text="_x")
    assert names(after) == ["a.tar_x.gz", "b_x.txt"]
    before = call(RENAME, ctx, after, text="y_", add_where="before")
    assert names(before) == ["y_a.tar_x.gz", "y_b_x.txt"]


def test_replace_text_in_the_stem_ignoring_case(
    work: Path, ctx: FakeRunContext
) -> None:
    items = make(work, "Holiday.txt")
    assert names(
        call(RENAME, ctx, items, mode="replace_text", find="holi", replace_with="trip")
    ) == ["tripday.txt"]


def test_replace_text_match_case(work: Path, ctx: FakeRunContext) -> None:
    items = make(work, "Holiday.txt")
    result = call(
        RENAME,
        ctx,
        items,
        mode="replace_text",
        find="holi",
        replace_with="x",
        match_case=True,
    )
    assert names(result) == ["Holiday.txt"]


def test_replace_text_reaches_the_extension_only_when_the_stem_lacks_it(
    work: Path, ctx: FakeRunContext
) -> None:
    items = make(work, "a.jpeg")
    assert names(
        call(RENAME, ctx, items, mode="replace_text", find=".jpeg", replace_with=".jpg")
    ) == ["a.jpg"]


@pytest.mark.parametrize(
    ("case", "expected"),
    [("lower", "my file.txt"), ("upper", "MY FILE.txt"), ("title", "My File.txt")],
)
def test_change_case(work: Path, ctx: FakeRunContext, case: str, expected: str) -> None:
    items = make(work, "mY fILE.txt")
    assert names(call(RENAME, ctx, items, mode="change_case", case=case)) == [expected]


def test_number_in_order(work: Path, ctx: FakeRunContext) -> None:
    items = make(work, "z.txt", "y.txt")
    result = call(
        RENAME, ctx, items, mode="number", base_name="Trip", start_at=7, digits=3
    )
    assert names(result) == ["Trip 007.txt", "Trip 008.txt"]
    again = call(
        RENAME,
        ctx,
        result,
        mode="number",
        base_name="Trip",
        digits=1,
        number_where="before",
    )
    assert names(again) == ["1 Trip.txt", "2 Trip.txt"]


def test_a_bad_new_name_fails_naming_the_item(work: Path, ctx: FakeRunContext) -> None:
    items = make(work, "a.txt")
    with pytest.raises(ActionError, match=r"The new name for .*a\.txt"):
        call(RENAME, ctx, items, mode="replace_text", find="a", replace_with="b/c")


def test_the_same_name_is_not_a_clash(work: Path, ctx: FakeRunContext) -> None:
    items = make(work, "a.txt")
    assert names(
        call(RENAME, ctx, items, mode="change_case", case="lower", if_exists="fail")
    ) == ["a.txt"]


def test_if_exists_choices(work: Path, ctx: FakeRunContext) -> None:
    items = make(work, "a.txt", "ab.txt")
    one = ItemList.of(Kind.FILE, [items.values[0]])
    kept = call(RENAME, ctx, one, text="b")
    assert names(kept) == ["ab (2).txt"]
    items = make(work, "c.txt", "cd.txt")
    skipped = call(
        RENAME,
        ctx,
        ItemList.of(Kind.FILE, [items.values[0]]),
        text="d",
        if_exists="skip",
    )
    assert skipped.values == () and (work / "c.txt").exists()
    with pytest.raises(ActionError, match="already exists"):
        call(
            RENAME,
            ctx,
            ItemList.of(Kind.FILE, [items.values[0]]),
            text="d",
            if_exists="fail",
        )


def test_no_replace_choice_is_offered() -> None:
    field = next(f for f in RENAME.settings if f.key == "if_exists")
    assert [o.value for o in field.options] == ["keep_both", "skip", "fail"]


def test_fields_are_shown_by_mode() -> None:
    shown = {f.key: f.shown_when for f in RENAME.settings}
    assert shown["text"] == ("mode", "add_text") and shown["digits"] == (
        "mode",
        "number",
    )
    assert shown["mode"] is None and shown["if_exists"] is None
