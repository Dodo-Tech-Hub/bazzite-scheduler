"""The action library: add a definition to `DEFINITIONS` to add an action (FR-020)."""

import os

from bazzite_scheduler.actions.testing import EMIT_TEXT, RUN_COMMAND
from bazzite_scheduler.engine.contract import ActionDefinition
from bazzite_scheduler.engine.registry import Registry

DEFINITIONS: list[ActionDefinition] = []
TEST_DEFINITIONS: list[ActionDefinition] = [EMIT_TEXT, RUN_COMMAND]


def load_registry() -> Registry:
    """Build the registry; the hidden test actions need `BAZZITE_SCHEDULER_TEST_ACTIONS=1`."""
    definitions = list(DEFINITIONS)
    if os.environ.get("BAZZITE_SCHEDULER_TEST_ACTIONS") == "1":
        definitions.extend(TEST_DEFINITIONS)
    return Registry(definitions)
