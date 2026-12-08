"""The contract additions of research R25: shown_when, needs_person, check."""

import pytest

from bazzite_scheduler.engine.checks import IssueCode, check
from bazzite_scheduler.engine.contract import (
    CheckInput,
    FieldType,
    Option,
    Problem,
    SettingField,
)
from bazzite_scheduler.engine.registry import RegistryError
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry

MODE = SettingField(
    "mode",
    "Mode",
    FieldType.CHOICE,
    "simple",
    options=(Option("simple", "Simple"), Option("pro", "Pro")),
)


def codes(workflow, registry):  # type: ignore[no-untyped-def]
    return [(i.code, i.setting) for i in check(workflow, registry)]


def test_a_hidden_field_is_neither_required_nor_checked() -> None:
    detail = SettingField(
        "detail",
        "Detail",
        FieldType.TEXT,
        "",
        required=True,
        shown_when=("mode", "pro"),
    )
    registry = make_registry(make_definition("test.x", settings=(MODE, detail)))
    hidden = make_workflow([make_action("test.x", {"mode": "simple"})])
    assert check(hidden, registry) == []
    wrong_type = make_workflow([make_action("test.x", {"mode": "simple", "detail": 5})])
    assert check(wrong_type, registry) == []
    shown = make_workflow([make_action("test.x", {"mode": "pro"})])
    assert [(i.code, i.setting) for i in check(shown, registry)] == [
        (IssueCode.MISSING_SETTING, "detail")
    ]
    filled = make_workflow([make_action("test.x", {"mode": "pro", "detail": "x"})])
    assert check(filled, registry) == []


def test_shown_when_follows_the_default_of_the_controlling_field() -> None:
    detail = SettingField(
        "detail",
        "Detail",
        FieldType.TEXT,
        "",
        required=True,
        shown_when=("mode", "simple"),
    )
    registry = make_registry(make_definition("test.x", settings=(MODE, detail)))
    assert [
        i.setting for i in check(make_workflow([make_action("test.x")]), registry)
    ] == ["detail"]


def test_needs_person_and_needs_person_when_are_exclusive_and_add_the_choice() -> None:
    with pytest.raises(RegistryError):
        make_registry(
            make_definition(
                "test.x",
                settings=(MODE,),
                needs_person=True,
                needs_person_when=("mode", "pro"),
            )
        )
    for extra in ({"needs_person": True}, {"needs_person_when": ("mode", "pro")}):
        registry = make_registry(make_definition("test.x", settings=(MODE,), **extra))
        definition = registry.get("test.x")
        assert definition is not None
        added = [f for f in definition.settings if f.key == "if_nobody_can_answer"]
        assert len(added) == 1 and [o.value for o in added[0].options] == [
            "fail",
            "use_default",
        ]


def test_check_problems_become_action_problem_issues() -> None:
    def problems(given: CheckInput) -> list[Problem]:
        assert given.index == 0 and given.settings["mode"] == "pro"
        return [
            Problem("Pro needs a licence."),
            Problem("Only a hint.", blocks_run=False),
        ]

    registry = make_registry(
        make_definition("test.x", settings=(MODE,), check=problems)
    )
    issues = check(make_workflow([make_action("test.x", {"mode": "pro"})]), registry)
    assert [(i.code, i.blocks_run) for i in issues] == [
        (IssueCode.ACTION_PROBLEM, True),
        (IssueCode.ACTION_PROBLEM, False),
    ]
    assert issues[0].message == 'Action 1 "Fake": Pro needs a licence.'
    assert issues[0].action_index == 0
