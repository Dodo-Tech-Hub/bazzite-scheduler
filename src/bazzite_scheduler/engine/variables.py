"""Variables: substitution, built-ins, and the script environment (FR-028 to FR-030, FR-070).

ponytail: only VariableValue exists so far, substitution is built in the variables phase.
"""

import re
from dataclasses import dataclass

from bazzite_scheduler.engine.model import ItemList

NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}\Z")


@dataclass(frozen=True)
class VariableValue:
    """Run-time value: `text` is what `${name}` gives, `items` the list it came from."""

    text: str
    items: ItemList | None = None
