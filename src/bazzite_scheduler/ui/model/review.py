"""What the review dialog shows: one group per action in run order (data-model: ReviewView, FR-058)."""

import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, replace

from bazzite_scheduler.engine.contract import FieldType, PathOperation, TouchKind
from bazzite_scheduler.engine.hooks import TypeRules
from bazzite_scheduler.engine.model import Workflow, WorkflowType
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.review import ReviewEntry, ReviewTouch, review_summary

RUNS_ON_HOST = "Runs on the host"
ASKS_A_PERSON = "Asks a person"
DELETES_PERMANENTLY = "Deletes permanently"
OPERATION_TEXTS = {
    PathOperation.READ: "Reads",
    PathOperation.WRITE: "Writes",
    PathOperation.MOVE: "Moves",
    PathOperation.MOVE_TO_TRASH: "Moves to Trash",
    PathOperation.DELETE_PERMANENTLY: DELETES_PERMANENTLY,
}
MONOSPACE_FIELDS = frozenset({FieldType.SCRIPT, FieldType.COMMAND})
INPUT_LABEL = "Items from the step above"
INPUT_VALUE = "Every item it receives"
HIDDEN_CHARACTERS = "Contains hidden or direction-changing characters"
# Unicode categories shown as ⟨U+XXXX⟩: format (direction and zero-width marks), other controls, surrogates, private use, unassigned, line and paragraph separators. \n and \t stay.
_INVISIBLE = frozenset({"Cf", "Cc", "Cs", "Co", "Cn", "Zl", "Zp"})


def reveal(text: str) -> tuple[str, bool]:
    """`text` with each non-printing character spelled out as ⟨U+202E⟩, and whether any was found (Trojan Source)."""
    found = False
    out: list[str] = []
    for char in text:
        if char not in "\n\t" and unicodedata.category(char) in _INVISIBLE:
            found = True
            out.append(f"⟨U+{ord(char):04X}⟩")
        else:
            out.append(char)
    return "".join(out), found


@dataclass(frozen=True)
class ReviewTouchView:
    """One line of a group: what is touched, its value in full, and the operation."""

    label: str
    value: str
    operation: str | None
    monospace: bool
    callout: str | None
    hidden_callout: str | None = None


@dataclass(frozen=True)
class ReviewGroup:
    number: int
    title: str
    accessible_name: str
    runs_on_host: bool
    needs_person: bool
    touches: tuple[ReviewTouchView, ...]
    callouts: tuple[str, ...]
    disabled: bool = False


@dataclass(frozen=True)
class ReviewView:
    groups: tuple[ReviewGroup, ...]
    trigger_line: str

    @property
    def has_callouts(self) -> bool:
        return any(g.callouts for g in self.groups)


def _touch(touch: ReviewTouch) -> ReviewTouchView:
    callout = None
    if touch.permanent:
        callout = DELETES_PERMANENTLY
    elif touch.kind is TouchKind.COMMAND or touch.field_type in MONOSPACE_FIELDS:
        callout = RUNS_ON_HOST
    label, label_hidden = reveal(touch.label)
    value, value_hidden = reveal(touch.value)
    return ReviewTouchView(
        label,
        value,
        OPERATION_TEXTS[touch.operation] if touch.operation else None,
        touch.field_type in MONOSPACE_FIELDS,
        callout,
        HIDDEN_CHARACTERS if label_hidden or value_hidden else None,
    )


def _group(entry: ReviewEntry, disabled: bool) -> ReviewGroup:
    touches = [_touch(t) for t in entry.touches]
    if entry.input_touch is not None and entry.input_touch.operation is not None:
        operation = entry.input_touch.operation
        touches.append(
            ReviewTouchView(
                INPUT_LABEL,
                INPUT_VALUE,
                OPERATION_TEXTS[operation],
                False,
                DELETES_PERMANENTLY
                if operation is PathOperation.DELETE_PERMANENTLY
                else None,
            )
        )
    callouts: list[str] = []
    if entry.runs_on_host:
        callouts.append(RUNS_ON_HOST)
    if any(t.callout == DELETES_PERMANENTLY for t in touches):
        callouts.append(DELETES_PERMANENTLY)
    name, name_hidden = reveal(entry.name)
    if name_hidden or any(t.hidden_callout for t in touches):
        callouts.append(HIDDEN_CHARACTERS)
    number = entry.index + 1
    suffix = " (disabled)" if disabled else ""
    return ReviewGroup(
        number,
        name,
        f"Step {number}: {name}{suffix}",
        entry.runs_on_host,
        entry.needs_person,
        tuple(touches),
        tuple(callouts),
        disabled,
    )


def build_review(
    workflow: Workflow,
    registry: Registry,
    types: Mapping[WorkflowType, TypeRules] | None = None,
) -> ReviewView:
    """Group `review_summary` per action, in run order.

    Disabled actions are listed too, marked disabled: enabling one later must not be an unreviewed change.
    """
    # review_summary skips disabled actions, so summarise a copy with every action enabled.
    enabled = replace(
        workflow, actions=tuple(replace(a, disabled=False) for a in workflow.actions)
    )
    summary = review_summary(enabled, registry, types)
    return ReviewView(
        tuple(_group(e, workflow.actions[e.index].disabled) for e in summary.entries),
        reveal(summary.trigger_line)[0],
    )


__all__ = ["ReviewGroup", "ReviewTouchView", "ReviewView", "build_review"]
