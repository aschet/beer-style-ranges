# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""BJCP Beer Style Guidelines (1999, 2004, 2008, 2015, 2021).

The PDFs are read in the order in which the text flows. There a style starts
with its heading (``12C. English IPA``; 2015 and 2021 also have unnumbered
sub-styles such as ``Historical Beer: Gose``) and prints its vital statistics
as labelled values (``OG: 1.036-1.050``) before the next heading follows.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from .model import Style
from .numbers import NUMBER, find_ranges, parse_range, span
from .pdf import is_running, layout_lines, running_lines, stream_lines
from .text import compose, paragraph, titlecase, vocabulary

# Categories above this number are no beer (mead, cider, ...).
LAST_BEER_CATEGORY = {"1999": 24, "2004": 23, "2008": 23, "2015": 34, "2021": 34}

_NAME = r"[A-Z][A-Z ,&'’/()-]*[A-Z)]"
_UNLETTERED = re.compile(r"^(\d{1,2})\.\s*(\S.*)$")
_DOTS = re.compile(r"\.{3,}")
_CATEGORY = re.compile(rf"^(\d{{1,2}})\.\s+({_NAME})$")
_CATEGORY_HEADING = re.compile(rf"^\d{{1,2}}\.\s*{_NAME}$")  # 2008: 6.LIGHT HYBRID BEER
_CATEGORY_LINE = re.compile(r"^(\d{1,2})\.\s*\S.*\.{4,}")
_CATEGORY_TOC = re.compile(rf"(?<!\d)(\d{{1,2}})\.\s+({_NAME})\s*\.{{4,}}")
_STYLE = re.compile(r"^(\d{1,2})([A-Z])\.\s+(\S.*)$")
_SUBSTYLE_TOC = re.compile(r"^([A-Z][a-z][\w -]*: \S.*?)\s*\.{3,}\s*\d+\s*$")
_APPENDIX = re.compile(r"^APPENDIX [A-Z]\b")
_LOCAL_STYLES = re.compile(r"^APPENDIX [A-Z]: LOCAL STYLES$")  # 2015, 2021
_LOCAL = re.compile(r"^(X\d+)\.\s+(\S.*)$")
_LOCAL_REGION = re.compile(r"^(?:Argentine|Italian|Brazilian|New Zealand) Styles$")
_LABEL = re.compile(r"\b(OG|FG|IBUs?|SRM|ABV)(?:\s*:|\s+(?=\d))")
_QUANTITY = {"OG": "og", "FG": "fg", "IBU": "ibu", "IBUs": "ibu", "SRM": "srm", "ABV": "abv"}
_FOOTER = r"BJCP Beer Style|Guidelines –|Copyright"
_SECTION = re.compile(
    r"^(Overall Impression|Impression|Aroma|Appearance|Flavor|Mouthfeel|Comments|History"
    r"|Characteristic Ingredients|Ingredients|Style Comparison|Vital Statistics"
    r"|Commercial Examples|Tags|Entry Instructions):\s*"
)
_INTRODUCTION = re.compile(r"^INTRODUCTION TO\b")  # the guide goes on with a section
_STATISTICS_LINE = re.compile(r"^(?:OG|FG|IBUs?|SRM|ABV)\s*(?::|\s+\d)")
_NO_TEXT = ("Vital Statistics", "Tags")  # numbers and keywords, no description
_STOP = ("Commercial Examples", "Tags", "Style Comparison", "Entry Instructions")

_END = "appendix"  # code of the heading that ends the last style


def _toc(pdf: Path, lines: Sequence[str]) -> tuple[dict[int, str], dict[str, int]]:
    """The category names by number and the sub-styles with their category.

    The names come from the table of contents, where the layout text keeps the
    words of headings in small capitals apart, and else from the text (the 1999
    edition has no table of contents and some headings are not in it).
    """
    names: dict[int, str] = {}
    for line in layout_lines(pdf):
        for found in _CATEGORY_TOC.finditer(line):
            names.setdefault(int(found[1]), titlecase(found[2]))
    for line in lines:
        if match := _CATEGORY.match(line):
            names.setdefault(int(match[1]), titlecase(match[2]))
    substyles: dict[str, int] = {}
    category = 0
    for line in lines:
        if sub_style := _SUBSTYLE_TOC.match(line):
            substyles[sub_style[1]] = category
        elif heading := _CATEGORY_LINE.match(line):
            category = int(heading[1])
    return names, substyles


def _headings(
    lines: Sequence[str], names: dict[int, str], substyles: dict[str, int]
) -> list[tuple[int, str, str, str]]:
    """``(line, group, code, name)`` for every style heading of the guide."""
    found: list[tuple[int, str, str, str]] = []
    for number_, line in enumerate(lines):
        if _DOTS.search(line):
            continue
        style = _STYLE.match(line)
        if _APPENDIX.match(line):
            found.append((number_, "", _END, line))
        elif style and int(style[1]) in names:
            found.append((number_, names[int(style[1])], style[1] + style[2], style[3].strip()))
        elif line in substyles:
            found.append((number_, names.get(substyles[line], ""), "", line))
    local = next((i for i, line in enumerate(lines) if _LOCAL_STYLES.match(line)), len(lines))
    for number_ in range(local, len(lines)):
        if (heading := _LOCAL.match(lines[number_])) and not _DOTS.search(lines[number_]):
            found.append((number_, "Local Styles", heading[1], heading[2].strip()))
    lettered = {int(m[0]) for _, _, code, _ in found if (m := re.match(r"\d+", code))}
    for number, name in names.items():
        if number not in lettered:  # a category that is a style of its own: 7. INDIA PALE ALE
            wanted = _letters(name)
            found += [
                (i, name, str(number), name)
                for i, line in enumerate(lines)
                if (heading := _UNLETTERED.match(line))
                and int(heading[1]) == number
                and _letters(heading[2]).startswith(wanted)
                and not _DOTS.search(line)
            ]
    return sorted(found)


def _letters(text: str) -> str:
    return re.sub(r"[^A-Z/]", "", text.upper())


def _fields(block: Sequence[str]) -> dict[str, list[str]]:
    """The values printed after each label of the vital statistics.

    Several labels can share a line (``IBUs: 8-22  FG: 1.010-1.012``) and a
    value can go on in the lines below; a quantity with variants repeats its
    label. Some editions print part of the statistics after the commercial
    examples; there only lines that begin with a label count.
    """
    start = next((i for i, line in enumerate(block) if line.startswith("Vital Statistics")), None)
    if start is None:
        return {}
    fields: dict[str, list[str]] = {}
    current: str | None = None
    pair: tuple[str, str] | None = None  # quantities of a table row
    stopped = False
    for line in block[start:]:
        if line.startswith("Tags"):
            break
        stopped = stopped or line.startswith(_STOP)
        marks = [m for m in _LABEL.finditer(line) if not stopped or m.start() == 0]
        if not marks:
            if current and not stopped and re.match(r"^[\d.<>]", line):
                _continue(fields, current, pair, line)
            else:
                current, pair = None, None
            continue
        quantities = [_QUANTITY[m[1]] for m in marks]
        pair = (quantities[0], quantities[1]) if len(marks) == 2 else None
        for k, mark in enumerate(marks):
            end = marks[k + 1].start() if k + 1 < len(marks) else len(line)
            quantity = quantities[k]
            if stopped and quantity in fields:
                current = None
                continue
            current = quantity
            text = re.split(_FOOTER, line[mark.end() : end])[0].strip()
            fields.setdefault(quantity, []).append(text)
    return fields


def _continue(
    fields: dict[str, list[str]], current: str, pair: tuple[str, str] | None, line: str
) -> None:
    """Add a line below a label to its value; in a table row to the column it belongs to."""
    if pair and pair[1] == "abv":
        for text, percent in re.findall(rf"({NUMBER}\s*[-–]\s*{NUMBER}\s*(%?))", line):
            fields[pair[1] if percent else pair[0]].append(text)
    else:
        fields[current][-1] += " " + line


def _set(style: Style, quantity: str, values: list[str]) -> None:
    """Store the range of a quantity; several ranges (variants) are spanned."""
    text = " ".join(values)
    # remarks in parentheses ("(most are 3.1-3.8%)") are no variants
    ranges = find_ranges(re.sub(r"\([^)]*\)?", "", text))
    if quantity == "abv" and len(ranges) > 1:
        ranges = [r for r in ranges if r[2]]  # only the ranges printed in %
    if len(ranges) > 1:
        bounds = span(ranges)
        style.set(quantity, bounds.lo, bounds.hi)
        style.mark_envelope(quantity)
    elif parsed := parse_range(text):
        style.set(quantity, parsed.lo, parsed.hi)
        if parsed.open_upper:
            style.mark_open(quantity)


def _texts(block: Sequence[str], running: frozenset[str], words: frozenset[str]) -> tuple[str, str]:
    """The description and the commercial examples of a style.

    The description has a paragraph for each label (``Aroma:``) and none for the
    vital statistics and the tags; the text before the first label is the introduction of a
    sub-style. The style ends at the heading of the next category or of an
    introduction of the guide.
    """
    texts: dict[str, list[str]] = {}
    current = "Introduction"
    for line in block[1:]:
        if not line or is_running(line, running) or _STATISTICS_LINE.match(line):
            continue
        if (
            _CATEGORY_HEADING.match(line)
            or _APPENDIX.match(line)
            or _INTRODUCTION.match(line)
            or _LOCAL_REGION.match(line)
        ):
            break
        if label := _SECTION.match(line):
            current, line = label[1], line[label.end() :]
        texts.setdefault(current, []).append(line)
    sections = {
        label: text
        for label, lines in texts.items()
        if label not in _NO_TEXT and (text := paragraph(lines, words))
    }
    examples = sections.pop("Commercial Examples", "")
    if examples.lower() in ("none", "n/a"):
        examples = ""  # the guide names no beer
    return compose(sections, ("Introduction",)), examples


def extract(pdf: Path, edition: str) -> list[Style]:
    lines = stream_lines(pdf)
    running, words = running_lines(pdf), vocabulary(lines)
    heads = _headings(lines, *_toc(pdf, lines))
    styles = []
    for k, (start, group, code, name) in enumerate(heads):
        if code == _END or int(re.split(r"\D", code)[0] or 0) > LAST_BEER_CATEGORY[edition]:
            continue
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        block = lines[start:end]
        if (not code or code.isdigit()) and not any(
            line.startswith("Vital Statistics") for line in block
        ):
            continue  # a variant described within the style above, or a chart
        style = Style(name, group)
        style.description, style.examples = _texts(block, running, words)
        for quantity, values in _fields(block).items():
            _set(style, quantity, values)
        styles.append(style)
    return styles
