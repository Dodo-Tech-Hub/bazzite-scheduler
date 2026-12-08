from typing import Any

from bazzite_scheduler.engine.checks import Issue, check
from bazzite_scheduler.engine.contract import FieldType, Option, SettingField
from bazzite_scheduler.engine.model import Kind
from bazzite_scheduler.engine.registry import Registry
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition

FIELDS = (
    SettingField(
        key="name", label="Name", type=FieldType.TEXT, default="", required=True
    ),
    SettingField(
        key="count",
        label="Count",
        type=FieldType.NUMBER,
        default=2,
        minimum=1,
        maximum=5,
        integer=True,
    ),
    SettingField(
        key="mode",
        label="Mode",
        type=FieldType.CHOICE,
        default="a",
        options=(Option("a", "A"), Option("b", "B")),
    ),
    SettingField(key="var", label="Var", type=FieldType.VARIABLE, default=""),
    SettingField(
        key="many", label="Many", type=FieldType.TEXT_LIST, default=[], required=True
    ),
    SettingField(key="flag", label="Flag", type=FieldType.SWITCH, default=False),
)
DEFINITION = make_definition(
    "test.checked", name="Checked", settings=FIELDS, can_show_when_run=False
)
REGISTRY = Registry([DEFINITION])
GOOD: dict[str, Any] = {"name": "x", "many": ["a"]}


def issues_for(settings: dict[str, Any], **action: Any) -> list[Issue]:
    workflow = make_workflow(actions=[make_action("test.checked", settings, **action)])
    return check(workflow, REGISTRY)


def codes(issues: list[Issue]) -> list[str]:
    return [issue.code for issue in issues]


def test_a_valid_workflow_has_no_issues() -> None:
    assert issues_for(GOOD) == []


def test_unknown_action() -> None:
    workflow = make_workflow(actions=[make_action("nope.nothing")])
    [issue] = check(workflow, REGISTRY)
    assert issue.code == "unknown_action"
    assert issue.action_index == 0
    assert issue.blocks_run is True
    assert 'Action 1 "nope.nothing"' in issue.message


def test_action_too_new() -> None:
    assert codes(issues_for(GOOD, definition_version=2)) == ["action_too_new"]


def test_missing_setting_counts_empty_string_and_empty_list() -> None:
    assert codes(issues_for({"many": ["a"]})) == ["missing_setting"]
    assert codes(issues_for({"name": "", "many": ["a"]})) == ["missing_setting"]
    assert codes(issues_for({"name": "x", "many": []})) == ["missing_setting"]
    [issue] = issues_for({"name": "x"})
    assert issue.setting == "many"
    assert 'Action 1 "Checked"' in issue.message
    assert "Many" in issue.message


def test_unknown_setting() -> None:
    [issue] = issues_for({**GOOD, "surprise": 1})
    assert issue.code == "unknown_setting"
    assert issue.setting == "surprise"


def test_bad_setting_values() -> None:
    bad: list[dict[str, Any]] = [
        {"count": 0},
        {"count": 6},
        {"count": 2.5},
        {"count": True},
        {"count": "2"},
        {"mode": "c"},
        {"mode": 1},
        {"var": "1bad"},
        {"var": 3},
        {"flag": "yes"},
        {"name": 5},
        {"many": "a"},
        {"many": [1]},
    ]
    for extra in bad:
        found = issues_for({**GOOD, **extra})
        assert codes(found) == ["bad_setting_value"], extra
        assert found[0].setting == next(iter(extra))
        assert found[0].blocks_run is True


def test_good_values_at_the_limits() -> None:
    for extra in ({"count": 1}, {"count": 5}, {"var": "name_1"}, {"var": ""}):
        assert issues_for({**GOOD, **extra}) == []


def test_show_when_run_not_allowed() -> None:
    [issue] = issues_for(GOOD, show_when_run=True)
    assert issue.code == "show_when_run_not_allowed"


def test_every_issue_names_the_action_by_position_and_name() -> None:
    workflow = make_workflow(
        actions=[make_action("test.checked", GOOD), make_action("test.checked", {})]
    )
    issues = check(workflow, REGISTRY)
    assert {i.action_index for i in issues} == {1}
    assert all('Action 2 "Checked"' in i.message for i in issues)


def test_a_custom_title_is_used_in_messages() -> None:
    issues = issues_for({}, title="My step")
    assert issues
    assert all('Action 1 "My step"' in i.message for i in issues)


def test_kind_enum_is_used_by_definitions() -> None:
    assert DEFINITION.provides is Kind.ANY
