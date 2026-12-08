"""The action library: categories, search, and the description pane (data-model: LibraryModel)."""

from collections.abc import Callable
from enum import StrEnum

from bazzite_scheduler.engine.contract import ActionDefinition
from bazzite_scheduler.engine.registry import Registry

ALL_ACTIONS = "All Actions"
# The order of the 002 categories (002 spec, Category); others follow by name.
CATEGORIES = (
    "Files and Folders",
    "Text",
    "Internet",
    "Apps and System",
    "Utilities",
    "Notifications and Dialogs",
    "Flow Control",
    "Variables",
)
FALLBACK_ICON = "application-x-executable-symbolic"
CATEGORY_ICONS = {
    ALL_ACTIONS: "view-list-symbolic",
    "Files and Folders": "folder-symbolic",
    "Text": "format-text-bold-symbolic",
    "Internet": "network-workgroup-symbolic",
    "Apps and System": "applications-system-symbolic",
    "Utilities": "applications-utilities-symbolic",
    "Notifications and Dialogs": "preferences-system-notifications-symbolic",
    "Flow Control": "media-playlist-repeat-symbolic",
    "Variables": "accessories-text-editor-symbolic",
}


def icon_for(category: str) -> str:
    return CATEGORY_ICONS.get(category, FALLBACK_ICON)


class LibraryMode(StrEnum):
    ACTIONS = "actions"
    VARIABLES = "variables"


def _texts(definition: ActionDefinition) -> list[str]:
    d = definition.description
    return [
        definition.name,
        *definition.keywords,
        d.summary,
        d.input,
        d.result,
        d.options,
        d.requires,
        d.note,
    ]


class LibraryModel:
    """Actions of the open category or of a search, and the description of the selected one."""

    def __init__(self, registry: Registry, category: str = ALL_ACTIONS) -> None:
        self.registry = registry
        self.mode = LibraryMode.ACTIONS
        self.category = category if category in self.categories else ALL_ACTIONS
        self.category_before_search: str | None = None
        self.query = ""
        self.selected: str | None = None
        self._subscribers: list[Callable[[], None]] = []

    @property
    def categories(self) -> list[str]:
        """ "All Actions" first, then the 002 categories that have actions."""
        present = {d.category for d in self.registry.all()}
        known = [c for c in CATEGORIES if c in present]
        other = sorted(present - set(CATEGORIES), key=str.casefold)
        return [ALL_ACTIONS, *known, *other]

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._subscribers.append(callback)
        return lambda: (
            self._subscribers.remove(callback)
            if callback in self._subscribers
            else None
        )

    def _notify(self) -> None:
        for callback in list(self._subscribers):
            callback()

    def set_category(self, category: str) -> None:
        self.category = category
        self.category_before_search = None
        self.query = ""
        self._keep_selection()
        self._notify()

    def show(self, definition_id: str) -> bool:
        """Clear the search, switch to the action's category, and select it (FR-040); False for an unknown action."""
        definition = self.registry.get(definition_id)
        if definition is None:
            return False
        self.query = ""
        self.category_before_search = None
        self.category = (
            definition.category
            if definition.category in self.categories
            else ALL_ACTIONS
        )
        self.selected = definition_id
        self._notify()
        return True

    def set_query(self, query: str) -> None:
        """Searching shows All Actions; clearing the search restores the category (FR-020)."""
        searching = bool(query.strip())
        if searching and not self.query.strip():
            self.category_before_search = self.category
            self.category = ALL_ACTIONS
        elif not searching and self.category_before_search is not None:
            self.category = self.category_before_search
            self.category_before_search = None
        self.query = query
        self._keep_selection()
        self._notify()

    def _keep_selection(self) -> None:
        if self.selected not in {d.id for d in self.items}:
            self.selected = None

    @property
    def items(self) -> list[ActionDefinition]:
        definitions = (
            self.registry.all()
            if self.category == ALL_ACTIONS
            else self.registry.by_category(self.category)
        )
        needle = self.query.strip().casefold()
        if needle:
            definitions = [
                d for d in definitions if any(needle in t.casefold() for t in _texts(d))
            ]
        return definitions

    def select(self, definition_id: str | None) -> None:
        self.selected = definition_id
        self._notify()

    @property
    def description(self) -> list[tuple[str, str]]:
        """Heading and text of the selected action; sections without text are left out (FR-021)."""
        definition = self.registry.get(self.selected) if self.selected else None
        if definition is None:
            return []
        d = definition.description
        sections = (
            ("Summary", d.summary),
            ("Input", d.input),
            ("Result", d.result),
            ("Options", d.options),
            ("Requires", d.requires),
            ("Notes", d.note),
        )
        return [(heading, text) for heading, text in sections if text.strip()]

    @property
    def empty_text(self) -> str | None:
        if self.query.strip() and not self.items:
            return f'No actions match "{self.query.strip()}".'
        return None
