"""The action library: add a definition to `DEFINITIONS` to add an action (FR-020)."""

import os

from bazzite_scheduler.actions import (
    apps,
    dialogs,
    files,
    flow,
    internet,
    shell,
    text,
    variables,
)
from bazzite_scheduler.actions.testing import EMIT_TEXT, RUN_COMMAND
from bazzite_scheduler.engine.contract import ActionDefinition
from bazzite_scheduler.engine.registry import Registry

DEFINITIONS: list[ActionDefinition] = [
    files.GET_SPECIFIED,
    files.GET_FOLDER_CONTENTS,
    files.FILTER,
    files.COPY,
    files.MOVE,
    files.RENAME,
    files.TRASH,
    files.ARCHIVE,
    text.NEW_FILE,
    text.READ_FILE,
    internet.OPEN_URL,
    internet.DOWNLOAD,
    apps.LAUNCH,
    apps.QUIT,
    shell.SHELL_SCRIPT,
    dialogs.NOTIFICATION,
    dialogs.CONFIRM,
    dialogs.ASK_TEXT,
    flow.PAUSE,
    flow.LOOP,
    flow.RUN_WORKFLOW,
    variables.SET,
    variables.GET,
]
TEST_DEFINITIONS: list[ActionDefinition] = [EMIT_TEXT, RUN_COMMAND]


def load_registry() -> Registry:
    """Build the registry; the hidden test actions need `BAZZITE_SCHEDULER_TEST_ACTIONS=1`."""
    definitions = list(DEFINITIONS)
    if os.environ.get("BAZZITE_SCHEDULER_TEST_ACTIONS") == "1":
        definitions.extend(TEST_DEFINITIONS)
    return Registry(definitions)
