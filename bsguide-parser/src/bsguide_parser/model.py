# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""The styles read from a guide edition and the CSV and JSON files they are written to.

A guide edition becomes a list of :class:`Style`. A :class:`Range` keeps the
bounds exactly as the guide prints them (``"1.040"``, ``"4.0"``), because the
files are meant to show the published spelling.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

# The quantities in the order of the file columns, see the README.
QUANTITIES = ("og", "oe", "fg", "ae", "ibu", "srm", "ebc", "abv", "abw")

COLUMNS = (
    "name",
    "group",
    *tuple(f"{q}_{bound}" for q in QUANTITIES for bound in ("min", "max")),
    "note",
)


@dataclass(frozen=True)
class Range:
    """The bounds of one quantity as printed; an empty string is no bound."""

    lo: str = ""
    hi: str = ""


@dataclass
class Style:
    """One style of a guide edition.

    ``open_upper`` lists the quantities printed as ``a-b+`` (the upper bound is
    no limit) and ``envelope`` those for which the guide prints several ranges
    for variants of the style and the bounds span all of them. ``description``
    is the text the guide prints about the style, one paragraph per line, and
    ``examples`` the beers it names as examples.
    """

    name: str
    group: str = ""
    values: dict[str, Range] = field(default_factory=dict)
    open_upper: list[str] = field(default_factory=list)
    envelope: list[str] = field(default_factory=list)
    description: str = ""
    examples: str = ""

    def set(self, quantity: str, lo: str, hi: str) -> None:
        if quantity not in QUANTITIES:
            raise ValueError(f"unknown quantity {quantity!r}")
        self.values[quantity] = Range(lo, hi)

    def mark_open(self, quantity: str) -> None:
        if quantity not in self.open_upper:
            self.open_upper.append(quantity)

    def mark_envelope(self, quantity: str) -> None:
        if quantity not in self.envelope:
            self.envelope.append(quantity)

    @property
    def note(self) -> str:
        parts = []
        for label, quantities in (("open", self.open_upper), ("envelope", self.envelope)):
            if quantities:
                ordered = sorted(quantities, key=QUANTITIES.index)
                parts.append(f"{label}: " + " ".join(ordered))
        return "; ".join(parts)

    def ranges(self) -> dict[str, dict[str, str | bool]]:
        """The ranges of the style, by quantity; a bound the guide does not print is left out."""
        ranges: dict[str, dict[str, str | bool]] = {}
        for quantity in sorted(self.values, key=QUANTITIES.index):
            bounds = self.values[quantity]
            entry: dict[str, str | bool] = {}
            if bounds.lo:
                entry["min"] = bounds.lo
            if bounds.hi:
                entry["max"] = bounds.hi
            if quantity in self.open_upper:
                entry["open_upper"] = True
            if quantity in self.envelope:
                entry["envelope"] = True
            ranges[quantity] = entry
        return ranges

    def row(self) -> dict[str, str]:
        row = dict.fromkeys(COLUMNS, "")
        row["name"], row["group"], row["note"] = self.name, self.group, self.note
        for quantity, bounds in self.values.items():
            row[f"{quantity}_min"], row[f"{quantity}_max"] = bounds.lo, bounds.hi
        return row


def write_csv(target: Path | TextIO, styles: Iterable[Style]) -> None:
    """Write the styles as one file of the data set (UTF-8, LF line ends)."""
    if isinstance(target, Path):
        with open(target, "w", newline="", encoding="utf-8") as fh:
            write_csv(fh, styles)
        return
    writer = csv.DictWriter(target, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(style.row() for style in styles)


def write_json(
    target: Path | TextIO,
    guide: str,
    edition: str,
    styles: Iterable[Style],
    *,
    description: bool = True,
) -> None:
    """Write the styles as JSON; description and examples are left out where there are none."""
    if isinstance(target, Path):
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            write_json(fh, guide, edition, styles, description=description)
        return
    document = {
        "guide": guide,
        "edition": edition,
        "styles": [
            {
                "name": style.name,
                "group": style.group,
                "ranges": style.ranges(),
                **(
                    {
                        key: text
                        for key, text in (
                            ("description", style.description),
                            ("examples", style.examples),
                        )
                        if text
                    }
                    if description
                    else {}
                ),
            }
            for style in styles
        ],
    }
    json.dump(document, target, ensure_ascii=False, indent=2)
    target.write("\n")
