# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""Which guide and edition a PDF is, read from its title page."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from .bjcp import LAST_BEER_CATEGORY
from .pdf import stream_pages

_BA = re.compile(r"Brewers Association\s+(\d{4}) Beer Style Guidelines")
_EBS = re.compile(r"European Beer Star (\d{4})")
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
_REVISED = re.compile(r"Revised \d+/\d+/(\d\d)\b")


def _bjcp(title: str) -> str | None:
    if "beer judge certification program" not in title.lower():
        return None
    # The year of the edition precedes the copyright line; the oldest edition
    # states only the date of its revision.
    heading = re.split("copyright", title, flags=re.I)[0]
    if match := _YEAR.search(heading):
        edition = match[0]
    elif match := _REVISED.search(title):
        edition = "19" + match[1]
    else:
        return None
    return edition if edition in LAST_BEER_CATEGORY else None


_EDITION: dict[str, Callable[[str], str | None]] = {
    "bjcp": _bjcp,
    "ba": lambda title: m[1] if (m := _BA.search(title)) else None,
    "ebs": lambda title: m[1] if (m := _EBS.search(title)) else None,
}
GUIDES = tuple(_EDITION)


def identify(pdf: Path, guide: str | None = None) -> tuple[str, str]:
    """The guide (bjcp, ba or ebs) and the edition (year) of the PDF.

    With ``guide`` only this guide is tried.
    """
    pages = stream_pages(pdf)
    title = "\n".join(pages[0]) if pages else ""
    for name in (guide,) if guide else GUIDES:
        if edition := _EDITION[name](title):
            return name, edition
    raise ValueError(
        f"not a supported edition of the {guide.upper()} guide"
        if guide
        else "not a supported edition of the BJCP, BA or EBS guides"
    )
