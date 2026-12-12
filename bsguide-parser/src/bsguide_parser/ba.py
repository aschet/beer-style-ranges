# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""Brewers Association Beer Style Guidelines (2014 to 2026).

The table of contents lists the styles under their groups. The text of a
style starts with its name and ends with the statistics, a bulleted line
``Original Gravity (SG) 1.030-1.035 (7.6-8.8 degrees Plato) - Apparent Extract
... - Alcohol by Weight (Volume) ... - Hop Bitterness (IBU) ... - Color SRM
(EBC) ...`` in which most quantities are printed in two units.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from .model import Style
from .numbers import find_ranges, parse_range, span
from .pdf import is_running, running_lines, stream_lines
from .text import compose, paragraph, titlecase, vocabulary

_TOC_ENTRY = re.compile(r"^(\S.*?)\s*\.{4,}\s*\d+\s*$")
_GROUP = re.compile(r"(?i)(?:ale|lager|ales)\s+styles$|hybrid/mixed lagers or ales?$")
_TOP_GROUP = re.compile(r"(?i)^(?:ale|lager) styles$|^hybrid/mixed lagers or ales?$")
# label of the statistics -> (quantity of the first unit, of the second unit)
_LABELS = (
    ("og", r"Original\s+Gravity(?:\s*\((?:[°º˚]\s*Plato|SG)\))?"),
    ("fg", r"Apparent\s+Extract(?:\s*/\s*Final\s+Gravity)?(?:\s*\([^)]*\))?"),
    (
        "abw",
        r"Alcohol\s+by\s+Weight\s*(?:\d{1,2}\s*)?\(Volume\)|Alcohol\s+by\s+Weight"
        r"|Alcohol\s+by\s+Volume",
    ),
    ("ibu", r"(?:Hop\s+)?Bitterness\s*\(IBU\)|Hop Bitterness|IBU"),
    ("color", r"Color\s+SRM\s*\(EBC\)|Color\s+SRM|Color\s*\(SRM\)|SRM\s*\(EBC\)"),
)
_UNITS = {
    "og": ("og", "oe"),
    "fg": ("fg", "ae"),
    "abw": ("abw", "abv"),
    "ibu": ("ibu", None),
    "color": ("srm", "ebc"),
}
_START = re.compile(r"^[•●\s]*Original\s+Gravity")
_COLOR_DONE = re.compile(
    r"Color\s*SRM\s*(?:\(EBC\))?\s*(?:[\d<>]|[Vv]ar(?:y|ies)|[Nn]/?[Aa]|[Nn]ot)"
)
_EBC_LINE = re.compile(r"\(\s*[\d<>.][^()]*\)")
# Styles of which the text has a heading but the table of contents has no entry.
NOT_IN_TOC = {"2025": ("West Coast-Style Pilsener",)}

_LABELLED = re.compile(r"^([A-Z][A-Za-z&/, '-]{1,60}?):\s+(?=\S)")
_VARIES = re.compile(r"(?i)vari|vary|not specified|n/?a|none")


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _toc(lines: Sequence[str]) -> list[tuple[str, str]]:
    """The table of contents as ``(name, group)`` of every style, in order."""
    entries = []
    group = ""
    for line in lines:
        match = _TOC_ENTRY.match(line)
        if not match:
            continue
        name = match[1].strip()
        if _GROUP.search(name):
            group = "" if _TOP_GROUP.match(name) else titlecase(name)
        else:
            entries.append((name, group))
    return entries


def _positions(lines: Sequence[str], names: list[str], first: int) -> list[int | None]:
    """The line of each style name in the text after the table of contents.

    A name can wrap over up to three lines; the names follow in the order of
    the table of contents.
    """
    keys = [_key(line) for line in lines]
    positions: list[int | None] = []
    start = first
    for name in names:
        wanted = _key(name)
        found = None
        for i in range(start, len(lines)):
            collected = ""
            for k in range(3):
                if i + k >= len(lines):
                    break
                collected += keys[i + k]
                if collected == wanted:
                    found = i
                    break
                if not wanted.startswith(collected):
                    break
            if found is not None:
                break
        positions.append(found)
        if found is not None:
            start = found + 1
    return positions


def _statistics(block: Sequence[str]) -> tuple[int, str] | None:
    """The line where the statistics of a style start and their text, which can wrap."""
    for i, line in enumerate(block):
        mark = re.search(r"Original\s+Gravity\s*\([°º˚]\s*Plato\)\s*[\d<>]", line)
        if _START.match(line) or mark:
            text = [line[mark.start() :] if mark and not _START.match(line) else line]
            for following in block[i + 1 : i + 8]:
                joined = " ".join(text)
                if (
                    _COLOR_DONE.search(joined)
                    and joined.count("(") <= joined.count(")")
                    and not re.search(r"[-\u2013]\s*$", joined)
                ):
                    if not joined.endswith(")") and _EBC_LINE.match(following):
                        text.append(following)  # the second unit on a line of its own
                    break
                text.append(following)
            return i, " ".join(text)
    return None


def _segments(text: str) -> dict[str, str]:
    """The text after each label of the statistics."""
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\bminus\s+", "-", text)
    text = re.sub(r"(\d)-\s+\d{1,2}\s+(1\.\d{3})", r"\1-\2", text)  # page number
    text = re.sub(r"(\d%)-\s+\d{1,2}\s+(?=\d)", r"\1-", text)
    text = re.sub(r"(?<![\d])\.(\d)", r"0.\1", text)
    text = re.sub(r"(Alcohol by Weight(?: \(Volume\))?)\s+\d{1,2}\s+(?=[A-Za-z])", r"\1 ", text)
    text = re.sub(r"(Alcohol by Weight)\s+\d{1,2}\s+(?=\()", r"\1 ", text)
    cut = len(text)
    for _, pattern in _LABELS:
        marks = list(re.finditer(pattern, text, re.I))
        if len(marks) > 1:
            cut = min(cut, marks[1].start())  # the statistics of the next style
    text = re.sub(r"[●•]", " ", text[:cut])
    text = re.sub(r"\s+", " ", text).replace("–", "-").replace("−", "-")
    found = sorted(
        (m.start(), m.end(), key)
        for key, pattern in _LABELS
        if (m := re.search(pattern, text, re.I))
    )
    return {
        key: text[end : found[n + 1][0] if n + 1 < len(found) else len(text)].strip(" •●:")
        for n, (_, end, key) in enumerate(found)
    }


def _units(raw: str) -> tuple[str, str]:
    """``1.038-1.045 (9.5-11.2 °Plato)`` -> the text of both units."""
    raw = raw.strip()
    match = re.match(r"^(.*?)\s*\((.*)\)\s*$", raw)
    if match and re.search(r"\d", match[1]):
        return match[1], match[2]
    if match:
        return "", match[2]
    return raw, ""


def _store(style: Style, quantity: str, raw: str) -> None:
    raw = re.sub(r"(?i)[°º˚]?\s*plato|\bebc\b|\babw\b|\babv\b|%|\bibu\b", "", raw)
    raw = re.sub(r"\s+", " ", raw).strip(" ;,")
    if not raw or (not re.search(r"\d", raw)) or _VARIES.search(raw):
        return
    parsed = parse_range(raw)
    if parsed is None:  # text before the numbers: the bounds of every range in it
        ranges = find_ranges(raw)
        if not ranges:
            return
        parsed = span(ranges)
    lo, hi = parsed.lo, parsed.hi
    if parsed.open_upper:
        style.mark_open(quantity)
    if lo and hi and float(lo) > float(hi):
        lo, hi = hi, lo  # printed in reverse order
    style.set(quantity, lo, hi)


def _with_missing(
    entries: list[tuple[str, str]],
    positions: list[int | None],
    lines: Sequence[str],
    first: int,
    extra: Sequence[str],
) -> tuple[list[tuple[str, str]], list[int | None]]:
    """Add the styles that the table of contents lacks, at their place in the text."""
    for name in extra:
        (found,) = _positions(lines, [name], first)
        if found is None:
            continue
        index = next(
            (i for i, p in enumerate(positions) if p is not None and p > found), len(positions)
        )
        group = entries[index - 1][1] if index else ""
        entries.insert(index, (name, group))
        positions.insert(index, found)
    return entries, positions


def _description(
    block: Sequence[str], name: str, end: int, running: frozenset[str], words: frozenset[str]
) -> str:
    """The text between the name of a style and its statistics.

    Some editions print it in lines that begin with a label (``Color: Gold``);
    each of them is a paragraph of its own with its label.
    """
    skipped, collected = 0, ""
    while skipped < min(3, len(block)) and collected != _key(name):
        collected += _key(block[skipped])
        skipped += 1
    texts: dict[str, list[str]] = {}
    current = "Description"
    for line in block[skipped:end]:
        if not line or is_running(line, running):
            continue
        if label := _LABELLED.match(line):
            current, line = label[1], line[label.end() :]
        texts.setdefault(current, []).append(line)
    sections = {label: text for label, lines in texts.items() if (text := paragraph(lines, words))}
    return compose(sections, ("Description",))


def extract(pdf: Path, edition: str) -> list[Style]:
    lines = stream_lines(pdf, page_numbers=False)
    entries = _toc(lines)
    first = 1 + max(i for i, line in enumerate(lines) if _TOC_ENTRY.match(line))
    positions = _positions(lines, [name for name, _ in entries], first)
    entries, positions = _with_missing(
        entries, positions, lines, first, NOT_IN_TOC.get(edition, ())
    )
    running, words = running_lines(pdf), vocabulary(lines)
    styles = []
    for k, ((name, group), start) in enumerate(zip(entries, positions)):
        style = Style(name, group)
        if start is not None:
            following = [p for p in positions[k + 1 :] if p is not None]
            block = lines[start : following[0] if following else len(lines)]
            statistics = _statistics(block)
            style.description = _description(
                block, name, statistics[0] if statistics else len(block), running, words
            )
            if statistics:
                for label, raw in _segments(statistics[1]).items():
                    first_unit, second_unit = _UNITS[label]
                    one, two = _units(raw)
                    if second_unit is None:
                        _store(style, first_unit, one or two)
                    else:
                        _store(style, first_unit, one)
                        if two:
                            _store(style, second_unit, two)
        styles.append(style)
    return styles
