# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""Text of a PDF through ``pdftotext`` (poppler), as lines."""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from functools import cache
from pathlib import Path


def _pdftotext(pdf: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["pdftotext", *args, str(pdf), "-"],
            capture_output=True,
            text=True,
            errors="replace",
            check=True,
        )
    except FileNotFoundError:
        raise SystemExit("pdftotext (poppler-utils) is required") from None
    except subprocess.CalledProcessError as error:
        raise OSError(error.stderr.strip() or "pdftotext failed") from None
    return done.stdout


@cache
def layout_lines(pdf: Path) -> tuple[str, ...]:
    """The text lines of the PDF in reading layout; pages are not separated."""
    return tuple(_pdftotext(pdf, "-layout").replace("\x0c", "").split("\n"))


@cache
def stream_pages(pdf: Path) -> tuple[tuple[str, ...], ...]:
    """The text lines of every page in the order the file draws them, stripped.

    For the guides this is the order of the text flow, so a style heading
    stands in front of the text of its style, whatever the page layout is.
    """
    pages_ = _pdftotext(pdf, "-raw").split("\x0c")
    return tuple(tuple(line.strip() for line in page.split("\n")) for page in pages_)


def stream_lines(pdf: Path, page_numbers: bool = True) -> tuple[str, ...]:
    """The lines of :func:`stream_pages` in one sequence.

    With ``page_numbers=False`` the lines that only hold a page number at the
    top or bottom of a page are left out.
    """
    lines: list[str] = []
    for page in stream_pages(pdf):
        content = [line for line in page if line]
        if not page_numbers:
            for index in (-1, 0):
                if content and re.fullmatch(r"\d{1,3}", content[index]):
                    content.pop(index)
        lines += [*content, ""]
    return tuple(lines)


def _shape(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip())


@cache
def running_lines(pdf: Path) -> frozenset[str]:
    """The shapes (numbers as ``#``) of the headers and footers that repeat on the pages."""
    pages = [[line for line in page if line] for page in stream_pages(pdf)]
    counts: Counter[str] = Counter()
    for content in pages:
        counts.update({_shape(line) for line in (*content[:2], *content[-2:])})
    return frozenset(shape for shape, count in counts.items() if count >= max(3, len(pages) // 4))


def is_running(line: str, running: frozenset[str]) -> bool:
    """Whether the line is a header, a footer or a page number."""
    return _shape(line) in running
