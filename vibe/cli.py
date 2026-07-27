"""Entry point for `python -m vibe`.

Phase 00 wires only --version. Every other subcommand in the §2.5 contract
arrives in Phase 03.
"""
import argparse

from . import __version__


def build_parser():
    parser = argparse.ArgumentParser(prog="vibe")
    parser.add_argument(
        "--version", action="store_true", help="print vibe's version and exit"
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"vibe {__version__}")
        return 0
    parser.print_help()
    return 0
