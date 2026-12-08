"""Command line entry: argument parsing and output only."""

import sys
from collections.abc import Sequence


def main(argv: Sequence[str]) -> int:
    if not argv:
        sys.stderr.write("usage: bazzite-scheduler <command> [options]\n")
        return 2
    sys.stderr.write(f"bazzite-scheduler: Unknown command {argv[0]!r}.\n")
    return 2
