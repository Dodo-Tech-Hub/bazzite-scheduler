"""Entry point for `python -m bazzite_scheduler` and the console script."""

import importlib
import sys
from collections.abc import Sequence

from bazzite_scheduler.cli.main import _missing
from bazzite_scheduler.cli.main import main as cli_main


def _start_ui(argv: Sequence[str]) -> int | None:
    """Run the window; None when this build has no UI (no `gi` or no `ui` modules)."""
    try:
        module = importlib.import_module("bazzite_scheduler.ui.app")
    except ModuleNotFoundError as error:
        if not _missing(error):
            raise
        return None
    code: int = module.main(list(argv))
    return code


def main() -> None:
    argv = sys.argv[1:]
    # D-Bus activation passes --gapplication-service, so those arguments belong to the window.
    if not argv or argv[0].startswith("--gapplication-"):
        code = _start_ui(argv)
        if code is not None:
            sys.exit(code)
    sys.exit(cli_main(argv))


if __name__ == "__main__":
    main()
