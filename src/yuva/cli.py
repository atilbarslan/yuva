"""Command line entry point for YUVA."""

import argparse
import sys
from collections.abc import Sequence

from yuva import __version__
from yuva.info import describe
from yuva.ulog import ULogError, read_ulog


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the yuva command."""
    parser = argparse.ArgumentParser(
        prog="yuva",
        description="Reads drone flight logs and finds faults in them.",
        epilog="Fault detection is not available yet.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="show the version and exit",
    )
    commands = parser.add_subparsers(dest="command", title="commands")
    info = commands.add_parser(
        "info",
        help="show what a log contains",
        description="Shows the content of a PX4 log. It does not search for faults.",
    )
    info.add_argument("file", help="path of a ULog file (.ulg)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code."""
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "info":
        return show_info(arguments.file)
    parser.print_help()
    return 0


def show_info(path: str) -> int:
    """Print the content of a log. Return 1 if the file cannot be read."""
    try:
        log = read_ulog(path)
    except OSError as error:
        print(f"yuva: cannot open {path!r}: {error.strerror}", file=sys.stderr)
        return 1
    except ULogError as error:
        print(f"yuva: cannot read {path!r}: {error}", file=sys.stderr)
        return 1
    print(describe(log))
    return 0
