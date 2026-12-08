"""Entry point for `python -m bazzite_scheduler` and the console script."""

import sys

from bazzite_scheduler.cli.main import main as cli_main


def main() -> None:
    sys.exit(cli_main(sys.argv[1:]))


if __name__ == "__main__":
    main()
