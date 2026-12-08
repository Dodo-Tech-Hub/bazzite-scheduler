from typing import Any

import pytest

from bazzite_scheduler.engine.contract import (
    Description,
    FieldType,
    Option,
    SettingField,
)
from bazzite_scheduler.engine.model import Kind
from bazzite_scheduler.engine.registry import Registry, RegistryError
from tests.unit.fake_actions import make_definition


def field(**overrides: object) -> SettingField:
    values: dict[str, object] = {
        "key": "text",
        "label": "Text",
        "type": FieldType.TEXT,
        "default": "",
    }
    values.update(overrides)
    return SettingField(**values)  # type: ignore[arg-type]


def test_get_all_and_by_category() -> None:
    zeta = make_definition("files.zeta", name="Zeta", category="Files")
    alpha = make_definition("text.alpha", name="Alpha", category="Text")
    registry = Registry([zeta, alpha])
    assert registry.get("files.zeta") is not None
    assert registry.get("nope.nothing") is None
    assert [d.name for d in registry.all()] == ["Alpha", "Zeta"]
    assert [d.id for d in registry.by_category("Files")] == ["files.zeta"]


def test_duplicate_id_names_the_definition() -> None:
    with pytest.raises(RegistryError, match=r"test\.fake"):
        Registry([make_definition(), make_definition()])


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"category": ""},
        {"description": Description(summary="")},
        {"id": "nodot"},
        {"id": "Test.Upper"},
        {"id": "test.9bad"},
        {"version": 0},
        {"settings": (field(), field())},
        {"settings": (field(key="Bad Key"),)},
        {"settings": (field(options=(Option("a", "A"),)),)},
        {"settings": (field(type=FieldType.CHOICE, default="a"),)},
        {"settings": (field(secret=True, type=FieldType.NUMBER, default=1),)},
        {"settings": (field(default=5),)},
        {"settings": (field(type=FieldType.SWITCH, default="yes"),)},
        {"settings": (field(type=FieldType.NUMBER, default=True),)},
        {"settings": (field(type=FieldType.TEXT_LIST, default="x"),)},
        {
            "settings": (
                field(
                    type=FieldType.CHOICE,
                    default="c",
                    options=(Option("a", "A"), Option("b", "B")),
                ),
            )
        },
        {"settings": (field(shown_when=("missing", True)),)},
        {"upgrades": {1: lambda s: s}},
        {"needs_person": True, "needs_person_when": ("text", "x")},
        {"settings": (field(key="if_nobody_can_answer"),)},
    ],
)
def test_load_rules_fail_naming_the_definition(overrides: dict[str, Any]) -> None:
    definition = make_definition(**{"id": "test.broken", **overrides})
    with pytest.raises(RegistryError, match=r"test\.broken|nodot|Test\.Upper|9bad"):
        Registry([definition])


def test_valid_settings_load() -> None:
    definition = make_definition(
        settings=(
            field(),
            field(
                key="mode",
                type=FieldType.CHOICE,
                default="a",
                options=(Option("a", "A"), Option("b", "B")),
            ),
            field(key="count", type=FieldType.NUMBER, default=3),
            field(key="on", type=FieldType.SWITCH, default=False),
            field(key="many", type=FieldType.TEXT_LIST, default=[]),
            field(key="password", secret=True),
            field(key="extra", shown_when=("on", True)),
        ),
        version=2,
        upgrades={1: lambda s: s},
    )
    assert Registry([definition]).get("test.fake") is not None


def test_if_nobody_can_answer_is_added() -> None:
    registry = Registry(
        [
            make_definition("test.person", needs_person=True),
            make_definition(
                "test.when", needs_person_when=("text", "ask"), settings=(field(),)
            ),
            make_definition("test.show", can_show_when_run=True),
        ]
    )
    for definition_id in ("test.person", "test.when", "test.show"):
        definition = registry.get(definition_id)
        assert definition is not None
        added = [s for s in definition.settings if s.key == "if_nobody_can_answer"]
        assert len(added) == 1
        assert added[0].type is FieldType.CHOICE
        assert added[0].default == "fail"
        assert [o.value for o in added[0].options] == ["fail", "use_default"]


def test_if_nobody_can_answer_is_not_added_without_a_reason() -> None:
    registry = Registry([make_definition(can_show_when_run=False)])
    definition = registry.get("test.fake")
    assert definition is not None
    assert definition.settings == ()


def test_accepts_and_provides_are_kept() -> None:
    registry = Registry(
        [make_definition(accepts=frozenset({Kind.TEXT}), provides=Kind.FILE)]
    )
    definition = registry.get("test.fake")
    assert definition is not None
    assert definition.accepts == {Kind.TEXT}
    assert definition.provides is Kind.FILE
