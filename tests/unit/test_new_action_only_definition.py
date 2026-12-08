"""A new action needs only its definition (spec US8 scenario 1, SC-009)."""

from bazzite_scheduler.engine.checks import IssueCode, check
from bazzite_scheduler.engine.contract import (
    Description,
    FieldType,
    SettingField,
)
from bazzite_scheduler.engine.launch import start_run
from bazzite_scheduler.engine.model import ItemList, Kind, Trigger
from bazzite_scheduler.storage.workflows import WorkflowStore
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry

SHOUT = make_definition(
    "test.shout",
    name="Shout",
    category="Text",
    description=Description(
        summary="Make text loud.",
        input="Text items.",
        result="The same items in capitals.",
        options="Add a suffix.",
    ),
    accepts=frozenset({Kind.TEXT}),
    provides=Kind.TEXT,
    settings=(
        SettingField("suffix", "Suffix", FieldType.TEXT, "!", required=True),
        SettingField("times", "Times", FieldType.NUMBER, 1, minimum=1, maximum=3),
    ),
    run=lambda items, settings, ctx: ItemList.of(
        Kind.TEXT, [v.upper() + str(settings["suffix"]) for v in items.values]
    ),
)


def test_the_definition_is_listed_with_everything_a_screen_needs() -> None:
    registry = make_registry(SHOUT)
    listed = registry.get("test.shout")
    assert listed is not None
    assert (listed.name, listed.category) == ("Shout", "Text")
    assert listed.description.input == "Text items."
    assert listed.accepts == frozenset({Kind.TEXT}) and listed.provides is Kind.TEXT
    assert [f.key for f in listed.settings][:2] == ["suffix", "times"]
    assert [d.id for d in registry.by_category("Text")] == ["test.shout"]


def test_settings_are_validated_from_the_schema_alone() -> None:
    registry = make_registry(SHOUT)
    good = make_workflow([make_action("test.shout", {"suffix": "?", "times": 2})])
    assert check(good, registry) == []
    bad = make_workflow([make_action("test.shout", {"suffix": "", "times": 9})])
    assert {i.code for i in check(bad, registry)} == {
        IssueCode.MISSING_SETTING,
        IssueCode.BAD_SETTING_VALUE,
    }


def test_it_runs_with_no_change_to_the_runner_or_files() -> None:
    workflow = make_workflow([make_action("test.shout", {"suffix": "?"})])
    WorkflowStore().save(workflow)
    outcome = start_run(
        workflow.id,
        registry=make_registry(SHOUT),
        trigger=Trigger.COMMAND_LINE,
        items=ItemList.of(Kind.TEXT, ["hi"]),
    )
    assert outcome.exit_code == 0
    assert outcome.output == ItemList.of(Kind.TEXT, ["HI?"])
