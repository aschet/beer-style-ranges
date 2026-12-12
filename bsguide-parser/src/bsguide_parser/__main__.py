# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""Read the ranges and the texts of the beer styles from the PDF of a guide edition."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from . import ba, bjcp, ebs
from .identify import GUIDES, identify
from .model import Style, write_csv, write_json

EXTRACTORS: dict[str, Callable[[Path, str], list[Style]]] = {
    "bjcp": bjcp.extract,
    "ba": ba.extract,
    "ebs": ebs.extract,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bsguide-parser", description=__doc__)
    parser.add_argument("pdf", type=Path, help="PDF of a BJCP, BA or EBS guide")
    parser.add_argument("--guide", choices=GUIDES, help="guide of the PDF, if it is not recognised")
    parser.add_argument(
        "--format",
        choices=("csv", "json"),
        default="csv",
        help="csv: the ranges as in the data set; json: also the open bounds and the texts",
    )
    parser.add_argument(
        "--no-description",
        action="store_true",
        help="json: leave out the description and the examples of the styles",
    )
    parser.add_argument(
        "output", type=Path, nargs="?", help="file to write, default standard output"
    )
    args = parser.parse_args(argv)
    if args.no_description and args.format != "json":
        parser.error("--no-description applies to --format json")
    try:
        guide, edition = identify(args.pdf, args.guide)
    except (OSError, ValueError) as error:
        parser.error(f"{args.pdf}: {error}")
    styles = EXTRACTORS[guide](args.pdf, edition)
    target = args.output or sys.stdout
    if args.format == "json":
        write_json(target, guide, edition, styles, description=not args.no_description)
    else:
        write_csv(target, styles)
    print(f"{guide} {edition}: {len(styles)} styles", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
