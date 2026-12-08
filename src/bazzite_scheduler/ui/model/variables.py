"""Rows of the bottom-pane Variables tab (data-model: VariablesModel)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from bazzite_scheduler.engine.checks import IssueCode, check
from bazzite_scheduler.engine.hooks import TypeRules
from bazzite_scheduler.engine.model import WorkflowType
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.document import (
    AddVariable,
    Edit,
    RemoveVariable,
    RenameVariable,
    SetVariableSecret,
    SetVariableValue,
    WorkflowDocument,
)

MASK = "•" * 8
DECLARATION_CODES = (IssueCode.BAD_VARIABLE_NAME, IssueCode.DUPLICATE_VARIABLE)


def masked(value: str, secret: bool, revealed: bool = False) -> str:
    """What may be shown of a variable value: secrets stay hidden unless the user revealed them on purpose."""
    return MASK if secret and value and not revealed else value


@dataclass(frozen=True)
class VariableRow:
    name: str
    value: str  # masked unless revealed
    secret: bool
    revealed: bool
    problem: str | None


class VariablesModel:
    """The workflow's variables as rows. Edits go through the document; a refused edit leaves the document alone and shows its message on the row."""

    def __init__(
        self,
        document: WorkflowDocument,
        registry: Registry,
        types: Mapping[WorkflowType, TypeRules],
    ) -> None:
        self.document = document
        self.registry = registry
        self.types = types
        self.revealed: set[str] = set()  # this session only, never saved
        self.rejected: dict[str, str] = {}
        self._subscribers: list[Callable[[], None]] = []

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

    @property
    def rows(self) -> list[VariableRow]:
        workflow = self.document.workflow
        stored: dict[str, str] = {}
        for issue in check(workflow, self.registry, self.types):
            if issue.code in DECLARATION_CODES and issue.variable is not None:
                stored.setdefault(issue.variable, issue.message)
        return [
            VariableRow(
                v.name,
                masked(v.value, v.secret, v.name in self.revealed),
                v.secret,
                v.name in self.revealed,
                self.rejected.get(v.name) or stored.get(v.name),
            )
            for v in workflow.variables
        ]

    def value_of(self, name: str) -> str:
        """The real value, for the entry that edits it; never put it in a message or the log."""
        return next(
            (v.value for v in self.document.workflow.variables if v.name == name), ""
        )

    def next_name(self) -> str:
        taken = {v.name for v in self.document.workflow.variables}
        name, number = "variable", 1
        while name in taken:
            number += 1
            name = f"variable_{number}"
        return name

    def toggle_reveal(self, name: str) -> None:
        self.revealed ^= {name}
        self._notify()

    def _apply(self, edit: Edit, row: str) -> str | None:
        """Apply `edit`; the message when it is refused (invalid or read only), None when it went through."""
        self.rejected.pop(row, None)
        try:
            applied = self.document.apply(edit)
        except ValueError as error:
            self.rejected[row] = str(error)
            self._notify()
            return str(error)
        if not applied:
            self._notify()
            return "The workflow cannot be edited while it runs."
        self._notify()
        return None

    def add(self, name: str | None = None) -> str | None:
        return self._apply(AddVariable(name or self.next_name()), name or "")

    def rename(self, old: str, new: str) -> str | None:
        if new == old:
            self.rejected.pop(old, None)
            self._notify()
            return None
        message = self._apply(RenameVariable(old, new), old)
        if message is None and old in self.revealed:
            self.revealed.discard(old)
            self.revealed.add(new)
        return message

    def set_value(self, name: str, value: str) -> str | None:
        return self._apply(SetVariableValue(name, value), name)

    def set_secret(self, name: str, secret: bool) -> str | None:
        if not secret:
            self.revealed.discard(name)
        return self._apply(SetVariableSecret(name, secret), name)

    def remove(self, name: str) -> str | None:
        self.revealed.discard(name)
        return self._apply(RemoveVariable(name), name)
