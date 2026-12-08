from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.contract import Description
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.library import (
    ALL_ACTIONS,
    CATEGORIES,
    CATEGORY_ICONS,
    FALLBACK_ICON,
    LibraryModel,
    icon_for,
)
from tests.unit.fake_actions import make_definition


def names(model: LibraryModel) -> list[str]:
    return [d.name for d in model.items]


def test_categories_start_with_all_actions_then_the_002_ones() -> None:
    model = LibraryModel(load_registry())
    assert model.categories[0] == ALL_ACTIONS
    assert model.categories[1:] == [c for c in CATEGORIES if c in model.categories]
    assert set(model.categories[1:]) >= {"Files and Folders", "Text", "Flow Control"}


def test_items_are_sorted_by_name_and_follow_the_category() -> None:
    registry = load_registry()
    model = LibraryModel(registry)
    assert names(model) == sorted(names(model), key=str.casefold)
    assert len(model.items) == len(registry.all())
    model.set_category("Text")
    assert model.items
    assert {d.category for d in model.items} == {"Text"}


def test_search_matches_name_keywords_and_description_case_insensitively() -> None:
    registry = Registry(
        [
            make_definition("test.alpha", name="Alpha", keywords=("Zebra",)),
            make_definition(
                "test.beta",
                name="Beta",
                description=Description(summary="Counts Giraffes.", note="Fragile"),
            ),
            make_definition("test.gamma", name="Gamma"),
        ]
    )
    model = LibraryModel(registry)
    for query, expected in (
        ("ALPHA", ["Alpha"]),
        ("zebra", ["Alpha"]),
        ("giraffe", ["Beta"]),
        ("fragile", ["Beta"]),
    ):
        model.set_query(query)
        assert names(model) == expected


def test_search_switches_to_all_actions_and_clearing_restores() -> None:
    model = LibraryModel(load_registry(), "Text")
    model.set_query("a")
    assert model.category == ALL_ACTIONS
    assert model.category_before_search == "Text"
    model.set_query("ab")  # still searching: the remembered category stays
    assert model.category_before_search == "Text"
    model.set_query("")
    assert model.category == "Text"
    assert model.category_before_search is None


def test_choosing_a_category_ends_the_search() -> None:
    model = LibraryModel(load_registry())
    model.set_query("copy")
    model.set_category("Internet")
    assert model.query == ""
    assert model.category == "Internet"


def test_empty_text_for_no_results() -> None:
    model = LibraryModel(load_registry())
    assert model.empty_text is None
    model.set_query("zzzzqqq")
    assert model.empty_text == 'No actions match "zzzzqqq".'


def test_description_leaves_out_empty_sections() -> None:
    registry = Registry(
        [
            make_definition(
                "test.d",
                description=Description(
                    summary="Does it.", input="Files", note="Careful"
                ),
            )
        ]
    )
    model = LibraryModel(registry)
    assert model.description == []
    model.select("test.d")
    assert model.description == [
        ("Summary", "Does it."),
        ("Input", "Files"),
        ("Notes", "Careful"),
    ]


def test_selection_is_dropped_when_it_leaves_the_list() -> None:
    model = LibraryModel(load_registry())
    model.select(model.items[0].id)
    chosen = model.selected
    assert chosen
    model.set_query("zzzzqqq")
    assert model.selected is None


def test_every_shipped_category_has_an_icon_and_unknown_falls_back() -> None:
    registry = load_registry()
    for definition in registry.all():
        assert definition.category in CATEGORY_ICONS
    assert icon_for("Nothing") == FALLBACK_ICON


def test_subscribers_are_called_and_can_leave() -> None:
    model = LibraryModel(load_registry())
    calls: list[int] = []
    unsubscribe = model.subscribe(lambda: calls.append(1))
    model.set_query("a")
    unsubscribe()
    model.set_query("")
    assert calls == [1]


def test_show_clears_the_search_and_selects_the_action_in_its_category() -> None:
    model = LibraryModel(load_registry())
    model.set_query("trash")
    assert model.show("files.trash")
    assert model.query == ""
    assert model.category == "Files and Folders"
    assert model.selected == "files.trash"
    assert "Move to Trash" in names(model)
    assert model.description
    assert not model.show("nope.nothing")
    assert model.selected == "files.trash"
