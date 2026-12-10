"""Read the text VDF files used by Steam event and condition probes."""

import re
from pathlib import Path

_TOKEN = re.compile(r'\s+|//[^\n]*|[{}]|"(?:[^"\\\r\n]|\\[^\r\n])*"')
_ESCAPE = re.compile(r'\\(["\\])')
_APP_ID = re.compile(r"[0-9]{1,20}")
_REGISTRY_LIMIT = 4 * 1024 * 1024


def parse_vdf(text: str) -> dict[str, object]:
    """Parse quoted key/value pairs and nested Valve KeyValues sections."""
    root: dict[str, object] = {}
    stack = [root]
    key: str | None = None
    offset = 0
    if text.startswith("\ufeff"):
        offset = 1
    while offset < len(text):
        match = _TOKEN.match(text, offset)
        if match is None:
            raise ValueError(f"Invalid VDF token at offset {offset}.")
        part = match[0]
        offset = match.end()
        if part.isspace() or part.startswith("//"):
            continue
        if part == "{":
            if key is None:
                raise ValueError("A VDF section needs a name.")
            section: dict[str, object] = {}
            stack[-1][key] = section
            stack.append(section)
            key = None
        elif part == "}":
            if key is not None or len(stack) == 1:
                raise ValueError("Unexpected end of a VDF section.")
            stack.pop()
        else:
            value = _ESCAPE.sub(r"\1", part[1:-1])
            if key is None:
                key = value
            else:
                stack[-1][key] = value
                key = None
    if len(stack) != 1 or key is not None:
        raise ValueError("Incomplete VDF document.")
    return root


def running_app_id(home: Path) -> str | None:
    """Return the running Steam App ID or None when Steam reports zero."""
    with (home / ".steam" / "registry.vdf").open(encoding="utf-8") as registry:
        text = registry.read(_REGISTRY_LIMIT + 1)
    if len(text) > _REGISTRY_LIMIT:
        raise ValueError("The Steam registry is too large.")
    value: object = parse_vdf(text)
    for key in ("hkcu", "software", "valve", "steam", "runningappid"):
        if not isinstance(value, dict):
            raise ValueError("Steam registry has no valid RunningAppID.")
        value = next(
            (item for name, item in value.items() if name.casefold() == key), None
        )
    if not isinstance(value, str) or not _APP_ID.fullmatch(value):
        raise ValueError("Steam registry has no valid RunningAppID.")
    return value if int(value) else None
