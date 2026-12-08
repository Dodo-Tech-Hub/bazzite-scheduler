"""Files the app writes outside its own folders: one ownership rule (research R24)."""

import os
import re
import stat
from pathlib import Path

from bazzite_scheduler.engine.model import is_uuid

MAX_READ = 64 * 1024
_MARKER = "# Managed by Bazzite Scheduler for workflow {id}. Do not edit: the app rewrites this file."
_MARKER_PATTERN = re.compile(
    r"^# Managed by Bazzite Scheduler for workflow (?P<id>\S+)\. "
    r"Do not edit: the app rewrites this file\.$"
)
_NAME_PATTERN = re.compile(
    r"^bazzite-scheduler-(?P<id>[0-9a-f-]{36})\.(service|timer|path|desktop)$"
)


def marker_line(workflow_id: str) -> str:
    return _MARKER.format(id=workflow_id)


def owner_of(path: Path) -> str | None:
    """The workflow id when `path` is a file the app owns, else None (never follows links)."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        text = os.read(descriptor, MAX_READ).decode("utf-8", errors="replace")
    except OSError:
        return None
    finally:
        os.close(descriptor)
    lines = text.split("\n", 2)
    line = lines[1] if lines[0].startswith("#!") and len(lines) > 1 else lines[0]
    found = _MARKER_PATTERN.match(line)
    if found is None or not is_uuid(found["id"]):
        return None
    named = _NAME_PATTERN.match(path.name)
    if named is not None and named["id"] != found["id"]:
        return None
    return str(found["id"])
