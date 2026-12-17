"""Affordable Mortgage Calculator web server entry point."""

from __future__ import annotations

import argparse
from typing import Sequence

from views.web_app import DEFAULT_HOST, DEFAULT_PORT, run_app


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="affordable",
        description="Run the Affordable mortgage calculator web server.",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help=f"Address to bind (default: {DEFAULT_HOST}).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Port to listen on (default: {DEFAULT_PORT}).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    run_app(host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
