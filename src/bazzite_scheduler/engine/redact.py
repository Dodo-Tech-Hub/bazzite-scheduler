"""Masking of secret values wherever the engine writes text (FR-032)."""

from collections.abc import Iterable

from bazzite_scheduler.engine.model import ItemList

HIDDEN = "[hidden]"


class Redactor:
    def __init__(self, values: Iterable[str] = ()) -> None:
        self._values: tuple[str, ...] = ()
        for value in values:
            self.add(value)

    def add(self, value: str) -> None:
        """Mask `value` from now on. An empty value is never masked."""
        if value and value not in self._values:
            self._values = tuple(sorted((*self._values, value), key=len, reverse=True))

    def apply(self, text: str) -> str:
        for value in self._values:
            text = text.replace(value, HIDDEN)
        return text

    def apply_items(self, items: ItemList) -> ItemList:
        return ItemList(items.kind, tuple(self.apply(v) for v in items.values))
