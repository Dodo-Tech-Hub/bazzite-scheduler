"""Command line entry: argument parsing and output only (contracts/cli.md)."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TextIO

from bazzite_scheduler import __version__
from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.cli.output import (
    PROGRAM,
    PlainPrinter,
    VerbosePrinter,
    json_document,
)
from bazzite_scheduler.engine.launch import (
    check_overrides,
    open_workflow,
    parse_overrides,
    start_run,
)
from bazzite_scheduler.engine.model import NO_ITEMS, ItemList, Kind, Trigger
from bazzite_scheduler.storage.workflows import (
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)

EXAMPLES = """\
examples:
  bazzite-scheduler list
  bazzite-scheduler run 6f1c2a8e-3b4d-4c5e-9f00-112233445566 -v
  bazzite-scheduler run ./my-workflow.json --json
"""


def _fail(message: str, code: int) -> int:
    sys.stderr.write(f"{PROGRAM}: {message}\n")
    return code


def _use_color(stream: TextIO) -> bool:
    return stream.isatty() and "NO_COLOR" not in os.environ


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="Run and list Bazzite Scheduler workflows.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version", action="version", version=f"{PROGRAM} {__version__}"
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>")
    run = commands.add_parser(
        "run",
        help="run a workflow",
        description="Run a stored workflow by id, or a workflow file by path.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    run.add_argument("workflow", metavar="<workflow-id|path>")
    run.add_argument(
        "-i",
        dest="inputs",
        action="append",
        default=[],
        metavar="TEXT",
        help="add one text item (repeatable); '-i -' reads stdin, one item per line",
    )
    run.add_argument(
        "-D",
        dest="defines",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help=(
            "set a declared workflow variable for this run only (repeatable). "
            "Values may be visible in the process list: do not pass secrets this way"
        ),
    )
    run.add_argument(
        "-v", "--verbose", action="store_true", help="show progress on stderr"
    )
    run.add_argument(
        "--json", action="store_true", help="print one JSON document on stdout"
    )
    listing = commands.add_parser(
        "list",
        help="list stored workflows",
        description="List every stored workflow, sorted by name.",
        allow_abbrev=False,
    )
    listing.add_argument("--json", action="store_true", help="print a JSON array")
    return parser


def _input_items(args: argparse.Namespace, paths: list[str]) -> ItemList | str:
    """The run's input items, or a usage error message."""
    if paths and args.inputs:
        return "-i cannot be combined with file arguments after --."
    if paths:
        return ItemList.of(
            Kind.FILE,
            (p if os.path.isabs(p) else os.path.join(os.getcwd(), p) for p in paths),
        )
    if not args.inputs:
        return NO_ITEMS
    if args.inputs.count("-") > 1:
        return "-i - can be used only once."
    values: list[str] = []
    for entry in args.inputs:
        values.extend(sys.stdin.read().splitlines() if entry == "-" else [entry])
    return ItemList.of(Kind.TEXT, values)


def _run(args: argparse.Namespace, paths: list[str]) -> int:
    items = _input_items(args, paths)
    if isinstance(items, str):
        return _fail(items, 2)
    try:
        overrides = parse_overrides(args.defines)
    except ValueError as error:
        return _fail(str(error), 2)
    registry = load_registry()
    if overrides:
        try:
            workflow = open_workflow(args.workflow, registry)
        except WorkflowNotFound, WorkflowLoadError:
            workflow = None  # start_run reports it (and records it for a stored id)
        if workflow is not None:
            problems = check_overrides(workflow, overrides)
            if problems:
                return _fail(problems[0], 2)
    observers: list[Any] = []
    if args.verbose:
        observers.append(VerbosePrinter(sys.stderr, color=_use_color(sys.stderr)))
    if not args.json:
        observers.append(PlainPrinter(sys.stdout, sys.stderr))
    try:
        outcome = start_run(
            args.workflow,
            registry=registry,
            trigger=Trigger.COMMAND_LINE,
            items=items,
            overrides=overrides,
            observers=observers,
            working_dir=Path.cwd(),
        )
    except (WorkflowNotFound, WorkflowLoadError) as error:
        return _fail(str(error), 3)
    if args.json and outcome.record is not None:
        sys.stdout.write(json_document(outcome.record, outcome.output))
    return outcome.exit_code


def _list(args: argparse.Namespace) -> int:
    stored = WorkflowStore().list()
    stored.sort(
        key=lambda s: ((s.workflow.name if s.workflow else s.id).casefold(), s.id)
    )
    if args.json:
        import json

        rows = [
            {
                "id": s.id,
                "name": s.workflow.name if s.workflow else None,
                "type": s.workflow.type.value if s.workflow else None,
                "trust": s.workflow.trust.value if s.workflow else None,
                "error": s.error,
            }
            for s in stored
        ]
        sys.stdout.write(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
        return 0
    for item in stored:
        if item.workflow is None:
            sys.stdout.write(f"{item.id}\t(cannot be loaded: {item.error})\n")
            continue
        line = f"{item.id}\t{item.workflow.name}\t{item.workflow.type.value}"
        if item.workflow.trust.value == "untrusted":
            line += "\tuntrusted"
        sys.stdout.write(line + "\n")
    return 0


def main(argv: Sequence[str]) -> int:
    parser = build_parser()
    arguments = list(argv)
    paths: list[str] = []
    if "--" in arguments:  # everything after the first `--` is a file item
        split = arguments.index("--")
        arguments, paths = arguments[:split], arguments[split + 1 :]
    try:
        args = parser.parse_args(arguments)
    except SystemExit as exit_request:
        return exit_request.code if isinstance(exit_request.code, int) else 2
    if args.command is None:
        parser.print_usage(sys.stderr)
        return 2
    if args.command == "run":
        return _run(args, paths)
    return _list(args)
