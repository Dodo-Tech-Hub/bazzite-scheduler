"""The action library: categories, search, and the description pane (data-model: LibraryModel)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from bazzite_scheduler.engine.contract import ActionDefinition
from bazzite_scheduler.engine.model import Variable
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.variables import BUILTINS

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


WORKFLOW_GROUP = "Workflow"
BUILTIN_GROUP = "Built-in"
VARIABLE_ICON = "accessories-text-editor-symbolic"
MASK = "\u2022" * 8
WORKFLOW_VARIABLE_TEXT = (
    "A variable of this workflow. Set its value in the Variables tab below the canvas."
)
HIDDEN_NOTE = "Secret: its value is hidden here, in logs, and in review."


@dataclass(frozen=True)
class VariableItem:
    """One entry of the Variables item column; `token` is what gets inserted."""

    name: str
    group: str
    explanation: str
    secret: bool = False

    @property
    def token(self) -> str:
        return f"${{{self.name}}}"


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

    def __init__(
        self,
        registry: Registry,
        category: str = ALL_ACTIONS,
        variables: Callable[[], Sequence[Variable]] = lambda: (),
    ) -> None:
        self.registry = registry
        self._variables = variables
        self.mode = LibraryMode.ACTIONS
        self.selected_variable: str | None = None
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

    def set_mode(self, mode: LibraryMode) -> None:
        """Switch between Actions and Variables; the search starts empty again."""
        if mode is self.mode:
            return
        self.mode = mode
        self.query = ""
        self.category_before_search = None
        self._notify()

    @property
    def variable_groups(self) -> list[tuple[str, list[VariableItem]]]:
        """The "Workflow" and "Built-in" groups, filtered by the search; empty groups are left out (FR-022)."""
        workflow = [
            VariableItem(
                v.name,
                WORKFLOW_GROUP,
                WORKFLOW_VARIABLE_TEXT + (" " + HIDDEN_NOTE if v.secret else ""),
                v.secret,
            )
            for v in self._variables()
        ]
        builtin = [VariableItem(n, BUILTIN_GROUP, t) for n, t in BUILTINS.items()]
        needle = self.query.strip().casefold()
        groups = []
        for group, items in ((WORKFLOW_GROUP, workflow), (BUILTIN_GROUP, builtin)):
            shown = [
                i
                for i in items
                if not needle
                or needle in i.name.casefold()
                or needle in i.explanation.casefold()
            ]
            if shown:
                groups.append((group, shown))
        return groups

    @property
    def variable_items(self) -> list[VariableItem]:
        return [i for _g, items in self.variable_groups for i in items]

    def select_variable(self, name: str | None) -> None:
        self.selected_variable = name
        self._notify()

    @property
    def variable_description(self) -> list[tuple[str, str]]:
        """Heading and text of the selected variable: what it is, its `${name}` form, and its value (secret values masked)."""
        item = next(
            (i for i in self.variable_items if i.name == self.selected_variable), None
        )
        if item is None:
            return []
        sections = [("Summary", item.explanation), ("Insert as", item.token)]
        if item.group == WORKFLOW_GROUP:
            value = next(
                (v.value for v in self._variables() if v.name == item.name), ""
            )
            shown = MASK if item.secret and value else value
            sections.append(("Value", shown or "(empty)"))
        return sections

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
        self.mode = LibraryMode.ACTIONS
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
        if self.mode is LibraryMode.VARIABLES:
            pass
        elif searching and not self.query.strip():
            self.category_before_search = self.category
            self.category = ALL_ACTIONS
        elif not searching and self.category_before_search is not None:
            self.category = self.category_before_search
            self.category_before_search = None
        self.query = query
        self._keep_selection()
        self._notify()

    def _keep_selection(self) -> None:
        if self.mode is LibraryMode.VARIABLES:
            if self.selected_variable not in {i.name for i in self.variable_items}:
                self.selected_variable = None
            return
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
        if self.mode is LibraryMode.VARIABLES:
            if self.query.strip() and not self.variable_items:
                return f'No variables match "{self.query.strip()}".'
            return None
        if self.query.strip() and not self.items:
            return f'No actions match "{self.query.strip()}".'
        return None
