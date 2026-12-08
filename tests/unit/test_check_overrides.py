import pytest

from bazzite_scheduler.engine.launch import check_overrides, parse_overrides
from bazzite_scheduler.engine.model import Variable
from tests.unit.builders import make_workflow

WORKFLOW = make_workflow(variables=[Variable("who", "x", False)])


def test_declared_names_are_accepted() -> None:
    assert check_overrides(WORKFLOW, {"who": "Deck"}) == []


def test_undeclared_name() -> None:
    assert check_overrides(WORKFLOW, {"missing": "1"}) == [
        '"missing" is not a variable of this workflow.'
    ]


def test_builtin_name() -> None:
    assert check_overrides(WORKFLOW, {"home": "/x"}) == [
        '"home" is a built-in variable and cannot be set.'
    ]


def test_only_the_first_equals_sign_splits() -> None:
    assert parse_overrides(["who=a=b"]) == {"who": "a=b"}
    assert parse_overrides(["who="]) == {"who": ""}


def test_the_last_repeated_value_wins() -> None:
    assert parse_overrides(["who=1", "other=x", "who=2"]) == {"who": "2", "other": "x"}


def test_a_missing_equals_sign_is_an_error() -> None:
    with pytest.raises(ValueError, match="NAME=VALUE"):
        parse_overrides(["who"])
