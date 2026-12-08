from bazzite_scheduler.engine.checks import check
from bazzite_scheduler.engine.contract import FieldType, SettingField
from bazzite_scheduler.engine.model import Variable
from bazzite_scheduler.engine.registry import Registry
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition

REGISTRY = Registry(
    [
        make_definition(
            "test.vars",
            name="Vars",
            settings=(
                SettingField("text", "Text", FieldType.TEXT, ""),
                SettingField("script", "Script", FieldType.SCRIPT, ""),
                SettingField("paths", "Paths", FieldType.PATH_LIST, []),
            ),
        )
    ]
)


def codes(
    variables: list[Variable], **settings: object
) -> list[tuple[str, str | None]]:
    workflow = make_workflow(
        actions=[make_action("test.vars", dict(settings))], variables=variables
    )
    return [(i.code, i.variable) for i in check(workflow, REGISTRY)]


def test_unknown_variable_names_the_action_and_variable() -> None:
    workflow = make_workflow(actions=[make_action("test.vars", {"text": "hi ${nope}"})])
    [issue] = check(workflow, REGISTRY)
    assert issue.code == "unknown_variable"
    assert issue.variable == "nope"
    assert issue.setting == "text"
    assert issue.action_index == 0
    assert issue.blocks_run is True
    assert 'Action 1 "Vars"' in issue.message
    assert "nope" in issue.message


def test_declared_and_builtin_variables_are_known() -> None:
    declared = [Variable("who", "x", False)]
    assert codes(declared, text="${who} ${home} ${date}") == []


def test_script_text_is_never_checked() -> None:
    assert codes([], script="echo ${anything}") == []


def test_every_value_of_a_list_is_checked() -> None:
    assert codes([], paths=["/a", "${missing}"]) == [("unknown_variable", "missing")]


def test_escaped_references_are_not_references() -> None:
    assert codes([], text="$${nope}") == []


def test_bad_duplicate_and_builtin_variable_names() -> None:
    assert codes([Variable("1bad", "", False)]) == [("bad_variable_name", "1bad")]
    assert codes([Variable("a-b", "", False)]) == [("bad_variable_name", "a-b")]
    assert codes([Variable("a", "", False), Variable("a", "", False)]) == [
        ("duplicate_variable", "a")
    ]
    assert codes([Variable("home", "", False)]) == [("bad_variable_name", "home")]


def test_variable_issues_have_no_action_index() -> None:
    workflow = make_workflow(variables=[Variable("1bad", "", False)])
    [issue] = check(workflow, REGISTRY)
    assert issue.action_index is None
    assert issue.setting is None
