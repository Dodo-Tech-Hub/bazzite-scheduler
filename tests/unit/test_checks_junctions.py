from typing import Any

from bazzite_scheduler.engine.checks import Junction, JunctionState, check, junctions
from bazzite_scheduler.engine.contract import ActionDefinition
from bazzite_scheduler.engine.model import Kind
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry


def definition(
    name: str, accepts: set[Kind], provides: Kind | None, **extra: Any
) -> ActionDefinition:
    values: dict[str, Any] = {"input_optional": False, **extra}
    return make_definition(
        f"test.{name}",
        name=name.title(),
        accepts=frozenset(accepts),
        provides=provides,
        **values,
    )


REGISTRY = make_registry(
    definition("text-out", set(), Kind.TEXT, input_optional=True),
    definition("url-out", set(), Kind.URL, input_optional=True),
    definition("any-out", set(), Kind.ANY, input_optional=True),
    definition("none-out", set(), None, input_optional=True),
    definition("file-in", {Kind.FILE}, Kind.FILE),
    definition("text-in", {Kind.TEXT}, Kind.TEXT),
    definition("maybe-in", {Kind.TEXT}, Kind.TEXT, input_optional=True),
)


def states(*names: str) -> list[JunctionState]:
    actions = [make_action(f"test.{n}") for n in names]
    return [j.state for j in junctions(make_workflow(actions=actions), REGISTRY)]


def test_all_states() -> None:
    assert states("text-out", "text-in") == [JunctionState.NONE, JunctionState.MATCH]
    assert states("text-out", "file-in")[1] is JunctionState.CONVERTED
    assert states("url-out", "file-in")[1] is JunctionState.MISMATCH
    assert states("url-out", "text-in")[1] is JunctionState.MATCH
    assert states("none-out", "text-in")[1] is JunctionState.NO_INPUT
    assert states("text-in")[0] is JunctionState.NO_INPUT


def test_an_any_provider_shows_no_warning() -> None:
    assert states("any-out", "file-in")[1] is JunctionState.MATCH


def test_input_optional_suppresses_the_no_input_warning() -> None:
    assert states("none-out", "maybe-in")[1] is JunctionState.NONE
    assert states("maybe-in")[0] is JunctionState.NONE


def test_ignore_input_and_disabled() -> None:
    actions = [
        make_action("test.url-out"),
        make_action("test.file-in", ignore_input=True),
        make_action("test.text-out", disabled=True),
        make_action("test.file-in"),
    ]
    found = junctions(make_workflow(actions=actions), REGISTRY)
    assert found[1].state is JunctionState.IGNORED
    assert found[2].state is JunctionState.NONE
    assert found[3].provider_index == 1
    assert found[3].state is JunctionState.MATCH


def test_a_disabled_provider_is_skipped() -> None:
    actions = [
        make_action("test.text-out"),
        make_action("test.url-out", disabled=True),
        make_action("test.file-in"),
    ]
    found = junctions(make_workflow(actions=actions), REGISTRY)
    assert found[2].provider_index == 0
    assert found[2].state is JunctionState.CONVERTED


def test_junction_fields() -> None:
    [first, second] = junctions(
        make_workflow(
            actions=[make_action("test.url-out"), make_action("test.file-in")]
        ),
        REGISTRY,
    )
    assert isinstance(second, Junction)
    assert second.action_index == 1
    assert second.provider_index == 0
    assert second.provided is Kind.URL
    assert second.accepts == frozenset({Kind.FILE})
    assert first.provider_index is None


def test_check_derives_kind_mismatch_from_junctions() -> None:
    workflow = make_workflow(
        actions=[make_action("test.url-out"), make_action("test.file-in")]
    )
    issues = check(workflow, REGISTRY)
    assert [i.code for i in issues] == ["kind_mismatch"]
    assert issues[0].action_index == 1
    assert issues[0].blocks_run is True
    assert 'Action 1 "Url-Out"' in issues[0].message
    assert 'Action 2 "File-In"' in issues[0].message
    mismatches = [
        j for j in junctions(workflow, REGISTRY) if j.state is JunctionState.MISMATCH
    ]
    assert [j.action_index for j in mismatches] == [i.action_index for i in issues]
