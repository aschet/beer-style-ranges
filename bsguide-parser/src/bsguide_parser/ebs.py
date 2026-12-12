# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""European Beer Star: Category Descriptions.

Every category has a heading (``12  Pale Ale``) followed by the block
``Analytics`` (in some editions the German ``Analytik``) with one labelled
line per quantity; alcohol is printed by weight and by volume.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from .model import Style
from .numbers import Parsed, parse_range
from .pdf import is_running, layout_lines, running_lines

_HEADING = re.compile(r"^(\d{1,2}|I{1,2})\s+(\S.*?)\s*$")
_BLOCK_START = ("Analyti", "Description", "Beschreibung")
_END = ("Description", "Beschreibung")
_NOTE = r"(?:\s*\([^)]*\))?"
# label of a line -> quantity of the file
_LABELS = (
    ("oe", rf"^(?:Original\s+gravity|Gravity){_NOTE}\s*:"),
    ("ae", rf"^(?:Appar[ae]nt\s+extract|Extract\s+apparent){_NOTE}\s*:"),
    ("alcohol", rf"^Al[ck]?ohol{_NOTE}\s*:?"),
    ("ibu", r"^Bitter(?:ness|e)\s*:?"),
    ("ebc", r"^Colou?r\s*:"),
)
_BY_WEIGHT = re.compile(r"by weight|Gew\.")
_BY_VOLUME = re.compile(r"by volume|Vol\.")
_UNITS = re.compile(
    r"°\s*Plato|IBU|EBC|%\s*(?:by\s+(?:weight|volume))?|by\s+(?:weight|volume)|Gew\.|Vol\.|\(.*?\)"
)
_BLOCK_LIMIT = 40


def _headings(lines: Sequence[str]) -> list[int]:
    """Indices of the category headings: they are followed by an analytics block."""
    found = []
    for i, line in enumerate(lines):
        match = _HEADING.match(line)
        if not match or re.search(r"\s{3,}", match[2]):
            continue
        following = [x.strip() for x in lines[i + 1 : i + 7] if x.strip()]
        if not any(x.startswith(_BLOCK_START) for x in following[:3]):
            continue
        if i < 100 and following[0].startswith(("0", "1", "2")):
            continue  # table of contents
        found.append(i)
    return found


def _body(lines: Sequence[str], start: int) -> list[str]:
    """The lines of a category from its heading up to its description."""
    body = []
    for line in lines[start + 1 : start + 1 + _BLOCK_LIMIT]:
        text = line.strip()
        if text.startswith(_END) or (_HEADING.match(line) and not text.startswith("Analyti")):
            break
        text = re.sub(r"\s{2,}o\s.*$", "", line.rstrip())  # typical examples
        text = re.sub(r"\s{3,}Typical.*$", "", text)
        text = text.strip()
        if text and not text.startswith(("Analyti", "Typical", "Typische", "o ")):
            body.append(text)
    return body


def _fields(body: list[str]) -> dict[str, list[str]]:
    """The text after each label; alcohol may continue on the lines below."""
    fields: dict[str, list[str]] = {}
    current = None
    for text in body:
        for key, pattern in _LABELS:
            match = re.match(pattern, text, re.I)
            if match:
                current = key
                fields.setdefault(key, []).append(text[match.end() :].strip())
                break
        else:
            if current == "alcohol" and re.search(r"by (volume|weight)|Gew\.|Vol\.", text):
                fields["alcohol"].append(text)
    return fields


def _range(text: str) -> Parsed | None:
    text = text.replace(",", ".")
    # the guides print "8.5.0" for 8.5 now and then
    text = re.sub(r"(\d+\.\d)\.0\b", r"\1", text)
    return parse_range(_UNITS.sub("", text))


def _style(name: str, body: list[str]) -> Style:
    style = Style(
        re.sub(r"[„“”\"]", "", re.sub(r"\s+(NEW|ADAPTION|NEU|ANPASSUNG)\b.*$", "", name)).strip()
    )
    fields = _fields(body)
    for quantity in ("oe", "ae", "ibu", "ebc"):
        if quantity in fields and (parsed := _range(fields[quantity][0])):
            style.set(quantity, parsed.lo, parsed.hi)
    for text in fields.get("alcohol", []):
        unit = "abw" if _BY_WEIGHT.search(text) else "abv" if _BY_VOLUME.search(text) else None
        if unit and (parsed := _range(text)):
            style.set(unit, parsed.lo, parsed.hi)
    return style


def _texts(block: Sequence[str], running: frozenset[str]) -> tuple[str, str]:
    """The typical examples (right of the analytics) and the description of a category.

    The description keeps the lines of the guide: they are mostly short statements.
    """
    marker = next((i for i, line in enumerate(block) if line.strip().startswith(_END)), len(block))
    examples = [m[1] for line in block[:marker] if (m := re.search(r"\s{2,}o\s+(\S.*?)\s*$", line))]
    description = [
        " ".join(line.split())
        for line in block[marker + 1 :]
        if line.strip() and not is_running(line, running)
    ]
    return "\n".join(description), ", ".join(examples)


def extract(pdf: Path, edition: str) -> list[Style]:
    lines = layout_lines(pdf)
    running = running_lines(pdf)
    headings = _headings(lines)
    styles = []
    for k, i in enumerate(headings):
        match = _HEADING.match(lines[i])
        assert match  # _headings found it
        style = _style(match[2], _body(lines, i))
        end = headings[k + 1] if k + 1 < len(headings) else len(lines)
        style.description, style.examples = _texts(lines[i:end], running)
        styles.append(style)
    return styles
