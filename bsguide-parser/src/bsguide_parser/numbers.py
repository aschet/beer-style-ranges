# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""Read the range of one quantity from the text a guide prints for it.

The bounds stay strings: ``1.040`` and ``4.0`` are kept as printed. Only the
notation is normalised (decimal comma to point, a missing leading zero added,
the typographic minus to a hyphen).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

NUMBER = r"[-−]?(?:\d+(?:[.,]\d+)?|[.,]\d+)"
_DASH = r"\s*(?:[-–—]|\bto\b)\s*"
_RANGE = re.compile(rf"({NUMBER})\s*%?{_DASH}({NUMBER})\s*(%?)")


@dataclass(frozen=True)
class Parsed:
    """A parsed range; ``open_upper`` is set for ``a-b+`` (``hi`` is no limit)."""

    lo: str
    hi: str
    open_upper: bool = False


def number(text: str) -> str:
    """A number as printed, in the notation of the files (``.77`` -> ``0.77``)."""
    text = text.strip().replace(",", ".").replace("−", "-")
    sign = "-" if text.startswith("-") else ""
    text = text.lstrip("-")
    return sign + ("0" + text if text.startswith(".") else text)


def parse_range(text: str) -> Parsed | None:
    """The range printed in ``text`` or ``None`` when it prints no number.

    ====================  ======================================
    printed               result
    ====================  ======================================
    ``30-45``             both bounds
    ``30-45+``            both bounds, ``open_upper``
    ``30+``, ``> 30``     lower bound only
    ``< 5``, ``up to 5``  upper bound only
    ``5``                 both bounds equal
    ====================  ======================================
    """
    text = re.sub(r"\s+", " ", text.replace("−", "-")).strip()
    bounded = re.match(rf"^({NUMBER})\s*%?{_DASH}({NUMBER})\s*%?\s*(\+?)", text)
    if bounded:
        return Parsed(number(bounded[1]), number(bounded[2]), bool(bounded[3]))
    lower = re.match(
        rf"^(?:(?:>=?|≥|over|above|greater than|more than)\s*({NUMBER})"
        rf"|({NUMBER})\s*%?\s*\+)",
        text,
        re.I,
    )
    if lower:
        return Parsed(number(lower[1] or lower[2]), "")
    upper = re.match(rf"^(?:<=?|≤|up to|below|under|max\.?)\s*({NUMBER})", text, re.I)
    if upper:
        return Parsed("", number(upper[1]))
    single = re.match(rf"^({NUMBER})\s*%?\s*$", text)
    if single:
        return Parsed(number(single[1]), number(single[1]))
    return None


def find_ranges(text: str) -> list[tuple[str, str, bool]]:
    """Every range ``a-b`` in ``text`` as ``(lo, hi, followed by a percent sign)``."""
    text = text.replace("\u2212", "-")
    return [(number(lo), number(hi), bool(percent)) for lo, hi, percent in _RANGE.findall(text)]


def span(ranges: list[tuple[str, str, bool]]) -> Parsed:
    """The smallest range that contains all of them (for the variants of a style)."""
    return Parsed(
        min((lo for lo, _, _ in ranges), key=float),
        max((hi for _, hi, _ in ranges), key=float),
    )
