"""Import rules of research R23 and the structure rule against catch-all modules."""

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "bazzite_scheduler"
PACKAGE = "bazzite_scheduler"
ENGINE_FORBIDDEN = {"actions", "storage", "cli", "triggers", "ui"}
OS_PROCESS_CALLS = {"system", "posix_spawn", "posix_spawnp"}
OS_PROCESS_PREFIXES = ("exec", "spawn")
CATCH_ALL_NAMES = {"utils", "helpers", "misc"}


@dataclass(frozen=True)
class Import:
    module: str
    lazy: bool
    line: int


def module_name(path: Path) -> str:
    relative = path.relative_to(SRC.parent).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def sources() -> Iterator[Path]:
    yield from sorted(SRC.rglob("*.py"))


def imports_of(path: Path) -> list[Import]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = module_name(path).split(".")
    if path.name != "__init__.py":
        package = package[:-1]
    found: list[Import] = []

    def visit(node: ast.AST, lazy: bool) -> None:
        for child in ast.iter_child_nodes(node):
            inside = lazy or isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
            if isinstance(child, ast.Import):
                found.extend(Import(a.name, inside, child.lineno) for a in child.names)
            elif isinstance(child, ast.ImportFrom):
                base = child.module or ""
                if child.level:
                    prefix = package[: len(package) - child.level + 1]
                    base = ".".join([*prefix, base] if base else prefix)
                found.append(Import(base, inside, child.lineno))
                found.extend(
                    Import(f"{base}.{a.name}", inside, child.lineno)
                    for a in child.names
                )
            visit(child, inside)

    visit(tree, False)
    return found


def area(module: str) -> str | None:
    parts = module.split(".")
    if parts[0] != PACKAGE or len(parts) < 2:
        return None
    return parts[1]


def uses_process_api(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lines: list[int] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "os"
            and (
                node.func.attr in OS_PROCESS_CALLS
                or node.func.attr.startswith(OS_PROCESS_PREFIXES)
            )
        ):
            lines.append(node.lineno)
    return lines


def test_gi_only_under_ui_and_never_under_ui_model() -> None:
    for path in sources():
        name = module_name(path)
        allowed = area(name) == "ui" and not name.startswith(f"{PACKAGE}.ui.model")
        for item in imports_of(path):
            if item.module.split(".")[0] == "gi":
                assert allowed, f"{path}:{item.line} imports gi"


def test_ui_imported_only_lazily_by_entry_points() -> None:
    entry_points = {f"{PACKAGE}.__main__", f"{PACKAGE}.cli.main"}
    for path in sources():
        name = module_name(path)
        if area(name) == "ui":
            continue
        for item in imports_of(path):
            if area(item.module) != "ui":
                continue
            assert name in entry_points, f"{path}:{item.line} imports ui"
            assert item.lazy, f"{path}:{item.line} imports ui at module level"


def test_only_the_bridge_starts_processes() -> None:
    bridge = f"{PACKAGE}.host.bridge"
    for path in sources():
        if module_name(path) == bridge:
            continue
        for item in imports_of(path):
            assert item.module.split(".")[0] != "subprocess", (
                f"{path}:{item.line} imports subprocess"
            )
        assert not uses_process_api(path), f"{path} starts a process"


def test_engine_import_rules() -> None:
    for path in sources():
        name = module_name(path)
        if area(name) != "engine":
            continue
        for item in imports_of(path):
            target = area(item.module)
            if target not in ENGINE_FORBIDDEN:
                continue
            launch = name == f"{PACKAGE}.engine.launch"
            assert launch and target in {"storage", "actions"}, (
                f"{path}:{item.line} imports {item.module}"
            )


def test_no_catch_all_modules() -> None:
    for path in sources():
        for part in path.relative_to(SRC).with_suffix("").parts:
            assert part not in CATCH_ALL_NAMES, f"{path} is a catch-all module"
