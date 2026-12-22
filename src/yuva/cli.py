"""Command line entry point for YUVA."""

import argparse
from collections.abc import Sequence

from yuva import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the yuva command."""
    parser = argparse.ArgumentParser(
        prog="yuva",
        description="Reads drone flight logs and finds faults in them.",
        epilog="Log analysis is not available yet.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="show the version and exit",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code.

    The command only supports --version for now. Without it, the help is shown.
    """
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
