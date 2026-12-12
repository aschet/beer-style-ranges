# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""Small helpers for the names and the running text printed in the guides."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence

_SMALL = {"and", "or", "of", "the", "with", "in"}


def titlecase(name: str) -> str:
    """``AMERICAN IPA`` -> ``American IPA``; the guides print category names in capitals."""
    if name.strip() == "IPA":
        return "IPA"
    words = name.lower().split(" ")
    text = " ".join(w if i and w in _SMALL else w.capitalize() for i, w in enumerate(words))
    return re.sub(r"(?<=[/\-(])([a-z])", lambda m: m[1].upper(), text)


_LIGATURES = re.compile("[\ufb00-\ufb06]")
_WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
_BROKEN = re.compile(r"([^\W\d_]+)-$")
_FRAGMENT = re.compile(r"[^\W\d_]+")


def clean(text: str) -> str:
    """The text without soft hyphens and with the ligatures (``\ufb02``) written out."""
    text = text.replace("\u00ad", "")
    return _LIGATURES.sub(lambda match: unicodedata.normalize("NFKC", match[0]), text)


def vocabulary(lines: Iterable[str]) -> frozenset[str]:
    """The words of a document, a hyphenated compound counted as one word."""
    return frozenset(word.lower() for line in lines for word in _WORD.findall(clean(line)))


def paragraph(lines: Sequence[str], words: frozenset[str]) -> str:
    """The lines of a running text as one paragraph.

    A word broken at the end of a line is joined without its hyphen when the
    document spells the joined word elsewhere and the hyphenated one nowhere
    (``lev-`` ``els``); else the hyphen stays (``light-`` ``bodied``).
    """
    text = ""
    for raw in lines:
        line = clean(raw).strip()
        if not line:
            continue
        broken, rest = _BROKEN.search(text), _FRAGMENT.match(line)
        if not text:
            text = line
        elif broken and rest:
            joined = (broken[1] + rest[0]).lower()
            hyphenated = (broken[1] + "-" + rest[0]).lower()
            text = (text[:-1] if joined in words and hyphenated not in words else text) + line
        elif text.endswith("-") and not text.endswith(" -"):
            text += line
        else:
            text += " " + line
    return text


def compose(sections: Mapping[str, str], unlabelled: Sequence[str]) -> str:
    """The sections as one text, one paragraph per section, each with its label.

    The sections named in ``unlabelled`` print only their text.
    """
    return "\n".join(
        text if label in unlabelled else f"{label}: {text}" for label, text in sections.items()
    )
