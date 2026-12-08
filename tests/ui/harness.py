"""A setting row wired to a dict instead of a document, for the row tests."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass
class State:
    value: Any
    sets: list[tuple[Any, bool]] = field(default_factory=list)
    variables: list[str] = field(default_factory=list)
    workflows: list[tuple[str, str]] = field(default_factory=list)
    merges_ended: int = 0


def make_row(
    setting: Any,
    value: Any,
    variables: Sequence[str] = (),
    workflows: Sequence[tuple[str, str]] = (),
) -> tuple[Any, State]:
    """Build the row for `setting`; every write lands in `state` and the row is refreshed like the canvas does."""
    from bazzite_scheduler.ui.setting_rows import RowContext, build_row

    state = State(value, variables=list(variables), workflows=list(workflows))
    holder: list[Any] = []

    def set_(new: Any, text_like: bool) -> None:
        state.sets.append((new, text_like))
        state.value = new
        holder[0].refresh()

    def end() -> None:
        state.merges_ended += 1

    context = RowContext(
        get=lambda: state.value,
        set=set_,
        end_merge=end,
        variables=lambda: state.variables,
        workflows=lambda: state.workflows,
    )
    row = build_row(setting, context)
    holder.append(row)
    return row, state


def setting(kind: str, **options: Any) -> Any:
    from bazzite_scheduler.engine.contract import FieldType, SettingField

    return SettingField(
        key=options.pop("key", "value"),
        label=options.pop("label", "Value"),
        type=FieldType(kind),
        default=options.pop("default", ""),
        **options,
    )
