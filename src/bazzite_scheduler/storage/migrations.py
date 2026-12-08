"""Workflow file migrations: one step per schema version (FR-005, research R8).

`STEPS[n]` turns a version `n` document into version `n + 1`. Every shipped version keeps its schema file
`schemas/workflow-v<n>.schema.json` and a fixture under `tests/fixtures/workflows/v<n>/`.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from bazzite_scheduler.storage import schema

CURRENT_VERSION = 1
STEPS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {}
SCHEMA_FOLDER: Path | None = None  # tests point this at a temporary schema folder


def workflow_schema(version: int) -> schema.Schema:
    """The schema of one workflow file version."""
    if SCHEMA_FOLDER is None:
        return schema.load_packaged(f"workflow-v{version}")
    loaded: schema.Schema = json.loads(
        (SCHEMA_FOLDER / f"workflow-v{version}.schema.json").read_text(encoding="utf-8")
    )
    return loaded
