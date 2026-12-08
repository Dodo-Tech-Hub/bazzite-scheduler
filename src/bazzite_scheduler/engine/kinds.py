"""Kind matching and converters (FR-022 to FR-024)."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from urllib.parse import urlsplit

from bazzite_scheduler.engine.model import ItemList, Kind


class Step(Enum):
    PASS = "pass"  # noqa: S105  passed unchanged
    RELABEL = (
        "relabel"  # file or url passed to text: same values, kind text, nothing noted
    )
    CONVERT = "convert"  # text to file or url: a converter runs and is noted
    MISMATCH = "mismatch"


@dataclass(frozen=True)
class Resolution:
    step: Step
    target: Kind | None = None


class ConversionError(Exception):
    """A converter could not turn the items into the wanted kind."""


# The FR-023 decision table after the "same kind or any" row: what a kind can become, in order.
TABLE: dict[Kind, tuple[tuple[Kind, Step], ...]] = {
    Kind.FILE: ((Kind.TEXT, Step.RELABEL),),
    Kind.URL: ((Kind.TEXT, Step.RELABEL),),
    Kind.TEXT: ((Kind.FILE, Step.CONVERT), (Kind.URL, Step.CONVERT)),
}


def resolve(provided: Kind, accepts: frozenset[Kind]) -> Resolution:
    """How items of kind `provided` reach an action that accepts `accepts`."""
    if provided is Kind.ANY or Kind.ANY in accepts or provided in accepts:
        return Resolution(Step.PASS)
    for wanted, step in TABLE.get(provided, ()):
        if wanted in accepts:
            return Resolution(step, wanted)
    return Resolution(Step.MISMATCH)


def relabel(items: ItemList) -> ItemList:
    return ItemList(Kind.TEXT, items.values)


def convert(items: ItemList, target: Kind, working_dir: Path) -> ItemList:
    """Turn text items into `file` or `url` items, skipping empty lines."""
    if target is Kind.FILE:
        return ItemList.of(
            Kind.FILE,
            (
                line if Path(line).is_absolute() else str(working_dir / line)
                for line in items.values
                if line.strip()
            ),
        )
    values: list[str] = []
    for number, line in enumerate(items.values, start=1):
        if not line.strip():
            continue
        if not urlsplit(line).scheme:
            raise ConversionError(
                f'Line {number} ("{line}") is not an address with a scheme, '
                "like https://example.com."
            )
        values.append(line)
    return ItemList.of(Kind.URL, values)
