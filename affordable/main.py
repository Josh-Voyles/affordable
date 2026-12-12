"""Affordable Mortgage Calculator entry point."""

from __future__ import annotations

import argparse
from typing import Sequence

from views.web_app import run_app


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="affordable",
        description="Run the Affordable mortgage calculator using Python's standard library.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Loopback address to bind (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Port to listen on (default: 0 for an ephemeral free port).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Print the local URL without launching a web browser.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    run_app(host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
