"""The review summary (FR-055, FR-072)."""

from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    FieldType,
    PathOperation,
    SettingField,
    Touch,
    TouchKind,
)
from bazzite_scheduler.engine.hooks import TypeRules
from bazzite_scheduler.engine.model import Action, WorkflowType
from bazzite_scheduler.engine.review import ReviewSummary, review_summary
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry


def field(
    key: str, type: FieldType = FieldType.TEXT, default: object = "", **more: object
) -> SettingField:
    return SettingField(key, key.title(), type, default, **more)  # type: ignore[arg-type]


def definition(id: str, *fields: SettingField, **more: object) -> ActionDefinition:
    return make_definition(id, name=id.split(".")[1].title(), settings=fields, **more)


def summary(actions: list[Action], *definitions: ActionDefinition) -> ReviewSummary:
    return review_summary(make_workflow(actions), make_registry(*definitions))


def test_entries_follow_run_order_and_skip_disabled_actions() -> None:
    result = summary(
        [
            make_action("test.a"),
            make_action("test.b", disabled=True),
            make_action("test.c"),
        ],
        definition("test.a"),
        definition("test.b"),
        definition("test.c"),
    )
    assert [(e.index, e.name) for e in result.entries] == [(0, "A"), (2, "C")]


def test_host_actions_and_always_listed_field_types() -> None:
    fields = (
        field("script", FieldType.SCRIPT),
        field("command", FieldType.COMMAND),
        field("file", FieldType.FILE),
        field("folder", FieldType.FOLDER),
        field("paths", FieldType.PATH_LIST, []),
        field("app", FieldType.APP),
        field("flow", FieldType.WORKFLOW),
        field("plain", FieldType.TEXT),
        field("rules", FieldType.FILE_RULES, []),
    )
    settings = {
        "script": "echo hi",
        "command": "ls",
        "file": "/a",
        "folder": "/b",
        "paths": ["/c", "/d"],
        "app": "org.gnome.Nautilus",
        "flow": "w-1",
        "plain": "ignored",
        "rules": [{"x": 1}],
    }
    result = summary(
        [make_action("test.host", settings)],
        definition("test.host", *fields, runs_on_host=True),
    )
    (entry,) = result.entries
    assert entry.runs_on_host
    listed = {t.label: t.value for t in entry.touches}
    assert listed == {
        "Script": "echo hi",
        "Command": "ls",
        "File": "/a",
        "Folder": "/b",
        "Paths": "/c, /d",
        "App": "org.gnome.Nautilus",
        "Flow": "w-1",
    }


def test_defaults_are_listed_when_the_action_does_not_override_them() -> None:
    result = summary(
        [make_action("test.x")],
        definition("test.x", field("command", FieldType.COMMAND, "ls")),
    )
    assert result.entries[0].touches[0].value == "ls"


def test_declared_touches_with_operation_and_the_when_rule() -> None:
    delete = Touch(
        TouchKind.PATH,
        PathOperation.MOVE_TO_TRASH,
        when=("permanent", True, PathOperation.DELETE_PERMANENTLY),
    )
    fields = (
        field("target", FieldType.TEXT, touch=delete),
        field("permanent", FieldType.SWITCH, False),
        field("url", FieldType.TEXT, touch=Touch(TouchKind.ADDRESS)),
    )
    spec = definition("test.rm", *fields)
    soft = summary(
        [make_action("test.rm", {"target": "~/x", "url": "https://e.x"})], spec
    )
    assert [(t.value, t.kind, t.operation) for t in soft.entries[0].touches] == [
        ("~/x", TouchKind.PATH, PathOperation.MOVE_TO_TRASH),
        ("https://e.x", TouchKind.ADDRESS, None),
    ]
    assert not soft.entries[0].touches[0].permanent
    hard = summary([make_action("test.rm", {"target": "~/x", "permanent": True})], spec)
    assert hard.entries[0].touches[0].operation is PathOperation.DELETE_PERMANENTLY
    assert hard.entries[0].touches[0].permanent


def test_input_touch() -> None:
    spec = definition("test.mv", input_touch=Touch(TouchKind.PATH, PathOperation.MOVE))
    entry = summary([make_action("test.mv")], spec).entries[0]
    assert (
        entry.input_touch is not None
        and entry.input_touch.operation is PathOperation.MOVE
    )


def test_needs_person_and_show_when_run() -> None:
    asks = definition("test.ask", needs_person=True)
    maybe = definition(
        "test.maybe", field("mode", FieldType.TEXT), needs_person_when=("mode", "ask")
    )
    shown = definition("test.shown")
    result = summary(
        [
            make_action("test.ask"),
            make_action("test.maybe", {"mode": "ask"}),
            make_action("test.maybe", {"mode": "auto"}),
            make_action("test.shown", show_when_run=True),
        ],
        asks,
        maybe,
        shown,
    )
    assert [e.needs_person for e in result.entries] == [True, True, False, True]


def test_secret_values_are_hidden() -> None:
    spec = definition(
        "test.s",
        field("token", FieldType.TEXT, secret=True, touch=Touch(TouchKind.COMMAND)),
    )
    result = summary([make_action("test.s", {"token": "s3cr3t"})], spec)
    assert result.entries[0].touches[0].value == "[hidden]"


def test_trigger_lines() -> None:
    manual = summary(
        [],
    )
    assert manual.trigger_line == "Runs when you press Run or from the command line."
    rules = {
        WorkflowType.SCHEDULED: TypeRules(
            check=lambda w, n: [], review_line=lambda w: "Every day at 9:00."
        )
    }
    workflow = make_workflow([], type=WorkflowType.SCHEDULED)
    result = review_summary(workflow, make_registry(), types=rules)
    assert result.trigger_line == "Every day at 9:00."
