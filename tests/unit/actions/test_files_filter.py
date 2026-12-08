"""Filter Files (spec US2)."""

from pathlib import Path

from bazzite_scheduler.actions.files import FILTER
from bazzite_scheduler.engine.contract import CheckInput
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from tests.unit.actions.conftest import FakeRunContext, call


def given(*paths: Path) -> ItemList:
    return ItemList.of(Kind.FILE, [str(p) for p in paths])


def test_all_versus_any_and_input_order(work: Path, ctx: FakeRunContext) -> None:
    paths = [work / n for n in ("b.png", "a.png", "a.txt")]
    for path in paths:
        path.write_text("")
    rules = ["name contains a", "extension is png"]
    every = call(FILTER, ctx, given(*paths), rules=rules)
    assert [Path(v).name for v in every.values] == ["a.png"]
    some = call(FILTER, ctx, given(*paths), rules=rules, match="any")
    assert [Path(v).name for v in some.values] == ["b.png", "a.png", "a.txt"]


def test_a_vanished_item_is_dropped_with_a_warning(
    work: Path, ctx: FakeRunContext
) -> None:
    gone = work / "gone.txt"
    result = call(FILTER, ctx, given(gone), rules=["name contains g"])
    assert result.values == ()
    assert ctx.messages(LogLevel.WARNING)


def test_no_match_gives_an_empty_list(work: Path, ctx: FakeRunContext) -> None:
    (work / "a").write_text("")
    assert call(FILTER, ctx, given(work / "a"), rules=["name is z"]).values == ()


def _check(rules: list[str]) -> list[str]:
    assert FILTER.check is not None
    problems = FILTER.check(CheckInput({"match": "all", "rules": rules}, None, 0))  # type: ignore[arg-type]
    assert all(p.blocks_run for p in problems)
    return [p.message for p in problems]


def test_the_check_blocks_a_bad_rule_or_no_rules() -> None:
    assert _check([])
    assert any("colour" in m for m in _check(["colour is red"]))
    assert _check(["name contains x"]) == []
