"""The cards of the canvas: what each card shows, from the workflow, the checks, and the run (data-model: CanvasModel)."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from bazzite_scheduler.engine import kinds
from bazzite_scheduler.engine.checks import (
    Issue,
    IssueCode,
    JunctionState,
    check,
    junctions,
)
from bazzite_scheduler.engine.contract import ActionDefinition
from bazzite_scheduler.engine.hooks import TypeRules
from bazzite_scheduler.engine.model import (
    Action,
    ActionOutcome,
    Kind,
    Workflow,
    WorkflowType,
)
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.library import icon_for
from bazzite_scheduler.ui.model.run_session import (
    ACTIVE,
    ActionState,
    ResultsView,
    RunSession,
    UiRunState,
    format_duration,
)

__all__ = [
    "CanvasModel",
    "CardStatus",
    "CardView",
    "Notch",
    "NotchState",
    "ResultsView",
    "build_cards",
    "first_problem_index",
    "insert_index",
    "move_index",
]

UNKNOWN_ICON = "dialog-question-symbolic"
KIND_NAMES = {
    Kind.FILE: "Files",
    Kind.TEXT: "Text",
    Kind.URL: "URLs",
    Kind.ANY: "Items",
}


class NotchState(StrEnum):
    NONE = "none"
    MATCH = "match"
    CONVERTED = "converted"
    MISMATCH = "mismatch"
    IGNORED = "ignored"
    NO_INPUT = "no_input"


class CardStatus(StrEnum):
    READY = "ready"
    WARNING = "warning"
    NEXT = "next"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class Notch:
    state: NotchState
    text: str = ""


NO_NOTCH = Notch(NotchState.NONE)


@dataclass(frozen=True)
class CardView:
    action_id: str
    position: int
    total: int
    title: str
    subtitle: str | None
    icon_name: str
    unknown: bool
    disabled: bool
    ignore_input: bool
    show_when_run: bool
    can_show_when_run: bool
    accepts_input: bool
    provides_items: bool
    notch: Notch
    warnings: tuple[str, ...]
    blocking: bool
    setting_problems: Mapping[str, str]
    status: CardStatus
    status_text: str
    duration_ms: int | None
    error: str | None
    results: ResultsView | None
    collapsed: bool
    accessible_label: str
    accessible_description: str


def kind_names(kinds_: Collection[Kind]) -> str:
    """ "Files or URLs": the names of kinds, in a stable order."""
    names = sorted(KIND_NAMES[k] for k in kinds_)
    return " or ".join(names)


def _notch(
    state: JunctionState, provided: Kind | None, accepts: frozenset[Kind]
) -> Notch:
    match state:
        case JunctionState.NONE:
            return NO_NOTCH
        case JunctionState.IGNORED:
            return Notch(NotchState.IGNORED, "Input ignored")
        case JunctionState.NO_INPUT:
            return Notch(
                NotchState.NO_INPUT, f"Expects {kind_names(accepts)}, gets nothing"
            )
        case JunctionState.MISMATCH:
            gets = KIND_NAMES[provided] if provided else "nothing"
            return Notch(
                NotchState.MISMATCH, f"Expects {kind_names(accepts)}, gets {gets}"
            )
        case JunctionState.CONVERTED:
            assert provided is not None  # noqa: S101
            target = kinds.resolve(provided, accepts).target
            assert target is not None  # noqa: S101
            return Notch(
                NotchState.CONVERTED, f"{KIND_NAMES[provided]} to {KIND_NAMES[target]}"
            )
        case _:
            return Notch(NotchState.MATCH, KIND_NAMES[provided] if provided else "")


def _status(
    action: Action,
    index: int,
    session: RunSession,
    has_warnings: bool,
) -> tuple[CardStatus, str]:
    """The first matching row of the decision table (data-model, Card status decision)."""
    state: ActionState | None = session.per_action.get(index)
    outcome = state.outcome if state else None
    if outcome is ActionOutcome.FAILED:
        return CardStatus.FAILED, "Failed"
    working = session.state in ACTIVE and session.state is not UiRunState.PAUSED
    if working and session.current == index and state is not None and outcome is None:
        return CardStatus.RUNNING, "Running"
    if session.state is UiRunState.PAUSED and session.next_index == index:
        return CardStatus.NEXT, "Next"
    if outcome is ActionOutcome.SUCCEEDED:
        ms = state.duration_ms if state else None
        return (
            CardStatus.DONE,
            f"Done in {format_duration(ms)}" if ms is not None else "Done",
        )
    # A card the last run skipped or never reached; while a run is active, later cards are still ready.
    if outcome is ActionOutcome.SKIPPED or (
        session.finished
        and session.cards_shown
        and outcome in (None, ActionOutcome.NOT_RUN)
    ):
        return CardStatus.SKIPPED, "Disabled" if action.disabled else "Skipped"
    if action.disabled:
        return CardStatus.SKIPPED, "Disabled"
    if has_warnings:
        return CardStatus.WARNING, "Warning"
    return CardStatus.READY, "Ready"


def build_cards(
    workflow: Workflow,
    registry: Registry,
    session: RunSession,
    types: Mapping[WorkflowType, TypeRules] | None = None,
    collapsed: Collection[str] = (),
    issues: Sequence[Issue] | None = None,
) -> list[CardView]:
    """One `CardView` per action, in run order."""
    found = list(issues) if issues is not None else check(workflow, registry, types)
    junction_list = junctions(workflow, registry)
    total = len(workflow.actions)
    cards: list[CardView] = []
    for index, action in enumerate(workflow.actions):
        definition = registry.get(action.definition)
        mine = [i for i in found if i.action_index == index]
        notch = NO_NOTCH
        if definition is not None:
            junction = junction_list[index]
            notch = _notch(junction.state, junction.provided, junction.accepts)
        # A mismatch is already a `kind_mismatch` issue; a missing input is not, so it is added here.
        warnings = [i.message for i in mine]
        if notch.state is NotchState.NO_INPUT:
            warnings.append(notch.text)
        problems: dict[str, str] = {}
        for issue in mine:
            if issue.setting and issue.code is not IssueCode.UNKNOWN_SETTING:
                problems.setdefault(issue.setting, issue.message)
        cards.append(
            _card(
                action,
                definition,
                index,
                total,
                notch,
                tuple(warnings),
                any(i.blocks_run for i in mine),
                problems,
                session,
                action.id in collapsed,
            )
        )
    return cards


def _card(
    action: Action,
    definition: ActionDefinition | None,
    index: int,
    total: int,
    notch: Notch,
    warnings: tuple[str, ...],
    blocking: bool,
    problems: dict[str, str],
    session: RunSession,
    collapsed: bool,
) -> CardView:
    unknown = definition is None
    name = definition.name if definition else f"Unknown action: {action.definition}"
    title = action.title or name
    status, status_text = _status(action, index, session, bool(warnings))
    run = session.per_action.get(index)
    accepts = definition.accepts if definition else frozenset[Kind]()
    label = f"Step {index + 1} of {total}: {title}"
    description = ". ".join(
        part
        for part in (
            name,
            status_text,
            f"Input: {kind_names(accepts) if accepts else 'none'}",
            notch.text,
            *warnings,
        )
        if part
    )
    return CardView(
        action_id=action.id,
        position=index + 1,
        total=total,
        title=title,
        subtitle=name if action.title else None,
        icon_name=icon_for(definition.category) if definition else UNKNOWN_ICON,
        unknown=unknown,
        disabled=action.disabled,
        ignore_input=action.ignore_input,
        show_when_run=action.show_when_run,
        can_show_when_run=bool(definition and definition.can_show_when_run),
        accepts_input=bool(accepts),
        provides_items=bool(definition and definition.provides is not None),
        notch=notch,
        warnings=warnings,
        blocking=blocking,
        setting_problems=problems,
        status=status,
        status_text=status_text,
        duration_ms=run.duration_ms if run else None,
        error=run.error if run else None,
        results=run.results if run else None,
        collapsed=collapsed,
        accessible_label=label,
        accessible_description=description,
    )


def insert_index(pointer_y: float, row_bounds: Sequence[tuple[float, float]]) -> int:
    """Where a drop at `pointer_y` lands: before the first row whose middle is below it.

    `row_bounds` holds (top, height) of each card row, top to bottom.
    """
    for index, (top, height) in enumerate(row_bounds):
        if pointer_y < top + height / 2:
            return index
    return len(row_bounds)


def move_index(source: int, insertion: int) -> int:
    """The index a card ends at when dropped at insertion point `insertion` of the list it came from."""
    return insertion - 1 if source < insertion else insertion


def first_problem_index(cards: Sequence[CardView]) -> int | None:
    """The first card with an issue that blocks a run (FR-048, FR-050)."""
    for index, card in enumerate(cards):
        if card.blocking:
            return index
    return None


class DocumentLike(Protocol):
    workflow: Workflow

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]: ...


class CanvasModel:
    """The cards of the open workflow plus the selection and the collapsed cards of this session."""

    def __init__(
        self,
        document: DocumentLike,
        registry: Registry,
        session: RunSession,
        types: Mapping[WorkflowType, TypeRules] | None = None,
    ) -> None:
        self.document = document
        self.registry = registry
        self.session = session
        self.types = types
        self.selected: str | None = None
        self.collapsed: set[str] = set()
        self._cards: list[CardView] | None = None
        self._subscribers: list[Callable[[], None]] = []
        self._unsubscribes = [
            document.subscribe(self._changed),
            session.subscribe(self._changed),
        ]

    def close(self) -> None:
        """Stop watching the document and the session (the page was popped)."""
        for unsubscribe in self._unsubscribes:
            unsubscribe()
        self._unsubscribes = []

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._subscribers.append(callback)
        return lambda: (
            self._subscribers.remove(callback)
            if callback in self._subscribers
            else None
        )

    def _changed(self) -> None:
        self._cards = None
        for callback in list(self._subscribers):
            callback()

    @property
    def cards(self) -> list[CardView]:
        """Built once per change of the document or the session (every run event used to rebuild them several times)."""
        if self._cards is None:
            self._cards = build_cards(
                self.document.workflow,
                self.registry,
                self.session,
                self.types,
                self.collapsed,
            )
        return self._cards

    def select(self, action_id: str | None) -> None:
        self.selected = action_id
        self._changed()

    def toggle_collapsed(self, action_id: str) -> None:
        self.collapsed ^= {action_id}
        self._changed()

    def insertion_index(self) -> int:
        """After the selected card, or at the end when none is selected (FR-023)."""
        for index, action in enumerate(self.document.workflow.actions):
            if action.id == self.selected:
                return index + 1
        return len(self.document.workflow.actions)

    def first_problem(self) -> int | None:
        return first_problem_index(self.cards)

    @property
    def warning_count(self) -> int:
        return sum(len(card.warnings) for card in self.cards)
