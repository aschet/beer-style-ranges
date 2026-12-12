#!/usr/bin/env python3
#
# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""Fill and merge the CSV files of published beer style ranges.

    python beer_style_ranges.py [--fill | --attenuation [--rbr]] [-o FILE] [SOURCE ...]

A SOURCE is a guide (``bjcp``) or one edition of a guide (``ba/2026``);
without a source all guides and editions are used. One edition is written as
it is, several are merged into one table with the columns ``guide`` and
``edition`` in front. ``--fill`` calculates the quantities a guide does not
publish from the ones it does (EBC from SRM, original gravity from original
extract, ...). ``--attenuation`` writes instead the mean apparent attenuation
of each source, see :func:`mean_apparent_attenuation`. The files in the
repository are never changed; the result goes to ``-o FILE`` or to the standard
output.

Examples:

    python beer_style_ranges.py --fill ba/2026 -o ba-2026-filled.csv
    python beer_style_ranges.py bjcp -o bjcp.csv         # all BJCP editions
    python beer_style_ranges.py --fill -o all.csv        # everything, filled
    python beer_style_ranges.py --attenuation bjcp/2008 bjcp/2021 ba/2026 ebs/2026
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Any, TextIO

Row = dict[str, str]
Convert = Callable[[float], float]

ROOT = Path(__file__).resolve().parent
GUIDES = ("bjcp", "ba", "ebs")
# The columns of every file, in this order.
FILE_COLUMNS = [
    "name",
    "group",
    "og_min",
    "og_max",
    "oe_min",
    "oe_max",
    "fg_min",
    "fg_max",
    "ae_min",
    "ae_max",
    "ibu_min",
    "ibu_max",
    "srm_min",
    "srm_max",
    "ebc_min",
    "ebc_max",
    "abv_min",
    "abv_max",
    "abw_min",
    "abw_max",
    "note",
]


# --- files -----------------------------------------------------------------


def files(sources: Sequence[str] | None = None) -> list[tuple[str, str, Path]]:
    """The CSV files as ``(guide, edition, path)``, oldest edition first.

    ``sources`` are guides (``bjcp``) or editions (``ba/2026``); none means all.
    """
    found = []
    for source in sources or GUIDES:
        guide, _, edition = source.removesuffix(".csv").partition("/")
        if guide not in GUIDES:
            raise SystemExit(f"unknown guide {guide!r}; one of {', '.join(GUIDES)}")
        paths = (
            [ROOT / guide / f"{edition}.csv"] if edition else sorted((ROOT / guide).glob("*.csv"))
        )
        for path in paths:
            if not path.is_file():
                raise SystemExit(f"no such file: {path.relative_to(ROOT)}")
            found.append((guide, path.stem, path))
    return found


def read(path: Path) -> list[Row]:
    """The rows of a file as dictionaries of strings."""
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# --- unit conversions ------------------------------------------------------


def srm_to_ebc(srm: float) -> float:
    """EBC = 25 / 12.7 x SRM = 1.968 x SRM (de Lange 2016, pp. 225-226).

    SRM is 12.7 x A430 and EBC is 25 x A430 (A430: absorbance at 430 nm, 1 cm).
    """
    return 25 / 12.7 * srm


def ebc_to_srm(ebc: float) -> float:
    """SRM = 12.7 / 25 x EBC = 0.508 x EBC (de Lange 2016, pp. 225-226)."""
    return ebc * 12.7 / 25


def extract_to_sg(extract: float) -> float:
    """Specific gravity (20/20) of a wort of ``extract`` degrees Plato (% w/w).

    Spedding (2016), Eq. 7.7 (one of the "Lincoln equations"):

        SG = P / (258.6 - P / 258.2 * 227.1) + 1

    Valid for typical beers; the Plato tables end at 20 % w/w.
    """
    return extract / (258.6 - extract / 258.2 * 227.1) + 1


def sg_to_extract(sg: float) -> float:
    """Degrees Plato (% w/w extract) of a liquid of specific gravity ``sg``.

    The inverse of :func:`extract_to_sg`:

        P = 258.6 (SG - 1) / (1 + 227.1 / 258.2 (SG - 1))
    """
    delta = sg - 1
    return 258.6 * delta / (1 + 227.1 / 258.2 * delta)


def sg_to_extract_simple(sg: float) -> float:
    """Degrees Plato of a liquid of specific gravity ``sg``: P = 259 - 259 / SG.

    The simple approximation used in Shwayder's spreadsheet of the BJCP 2008
    styles (formula of his columns "°P Avg"); about 0.05 °P below
    :func:`sg_to_extract` at 12 °P.
    """
    return 259 - 259 / sg


ETHANOL_SG = 0.7907  # SG of pure ethanol at 20/20 (Spedding 2016)


def abv_from_abw(abw: float, sg_beer: float) -> float:
    """% by volume from % by weight and the specific gravity of the beer.

    Spedding (2016), Eq. 7.6:  ABV = ABW * SG(beer) / 0.7907.
    """
    return abw * sg_beer / ETHANOL_SG


def abw_from_abv(abv: float, sg_beer: float) -> float:
    """% by weight from % by volume and the specific gravity of the beer."""
    return abv * ETHANOL_SG / sg_beer


# --- filling ---------------------------------------------------------------

# (quantity to fill, quantity it is calculated from, function, decimals).
# ABV and ABW also need the specific gravity of the beer, see fill().
_FILLS: list[tuple[str, str, Convert, int]] = [
    ("ebc", "srm", srm_to_ebc, 1),
    ("srm", "ebc", ebc_to_srm, 1),
    ("og", "oe", extract_to_sg, 3),
    ("oe", "og", sg_to_extract, 1),
    ("fg", "ae", extract_to_sg, 3),
    ("ae", "fg", sg_to_extract, 1),
]


def _number(x: float, decimals: int, keep_zeros: bool = False) -> str:
    text = f"{x:.{decimals}f}"
    return text if keep_zeros else text.rstrip("0").rstrip(".")


def _missing(row: Row, q: str) -> bool:
    return not (row[f"{q}_min"] or row[f"{q}_max"])


def _set(row: Row, target: str, source: str, convert: Convert, decimals: int) -> None:
    """Convert the bounds of ``source`` into those of ``target``.

    An empty bound (open) stays empty."""
    for end in ("min", "max"):
        value = row[f"{source}_{end}"]
        if value:
            # gravities are published with three decimals, 1.040 and not 1.04
            row[f"{target}_{end}"] = _number(
                convert(float(value)), decimals, target in ("og", "fg")
            )


def _sg_of_beer(row: Row) -> float | None:
    """The mean of the final gravity bounds, or ``None`` without any."""
    values = [float(row[f"fg_{end}"]) for end in ("min", "max") if row[f"fg_{end}"]]
    return sum(values) / len(values) if values else None


def fill(row: Row) -> Row:
    """Row with the missing quantities calculated from the published ones.

    A quantity is filled only when both its bounds are empty and its partner
    has a bound. EBC and SRM, original gravity and original extract, final
    gravity and apparent extract are each other's partners; so are ABV and
    ABW, calculated with the mean final gravity of the style as the gravity
    of the beer (Spedding's equation), so they need an FG or AE.
    """
    row = dict(row)
    for target, source, convert, decimals in _FILLS:
        if _missing(row, target) and not _missing(row, source):
            _set(row, target, source, convert, decimals)
    sg = _sg_of_beer(row)
    if sg is not None:
        for target, source, convert_with_sg in (
            ("abv", "abw", abv_from_abw),
            ("abw", "abv", abw_from_abv),
        ):
            if _missing(row, target) and not _missing(row, source):
                _set(row, target, source, partial(convert_with_sg, sg_beer=sg), 1)
    return row


# --- apparent attenuation --------------------------------------------------


def _open(row: Row, q: str) -> bool:
    """Whether the note says that the maximum of ``q`` is not a limit (``open: og fg``)."""
    kind, _, quantities = row["note"].partition(":")
    return kind == "open" and q in quantities.split()


def _middle(row: Row, q: str) -> float | None:
    """The middle of the closed range of a quantity, or ``None`` if a bound is open."""
    lo, hi = row[f"{q}_min"], row[f"{q}_max"]
    if not (lo and hi) or _open(row, q):
        return None
    return (float(lo) + float(hi)) / 2


def apparent_attenuation(row: Row, to_extract: Convert = sg_to_extract) -> float | None:
    """Apparent attenuation of a style as a fraction, or ``None``.

    (extract of the wort - apparent extract of the beer) / extract of the wort,
    each taken at the middle of the published range. Gravities (OG, FG) are
    converted to degrees Plato with ``to_extract`` (:func:`sg_to_extract`
    or :func:`sg_to_extract_simple`). An apparent extract below 0 degrees Plato
    (FG under 1.000, e.g. Brut IPA) is not limited; the attenuation is then
    above 100 %. Gravities are used when the guide publishes them, otherwise
    the extracts (OE, AE); the two are not mixed. A style with an open bound
    (also one marked ``open`` in the note) or a missing quantity has no value.
    """
    og, fg = _middle(row, "og"), _middle(row, "fg")
    if og is not None and fg is not None:
        wort, beer = to_extract(og), to_extract(fg)
    else:
        og, fg = _middle(row, "oe"), _middle(row, "ae")
        if og is None or fg is None:
            return None
        wort, beer = og, fg
    return (wort - beer) / wort


def mean_apparent_attenuation(
    rows: Sequence[Row], to_extract: Convert = sg_to_extract
) -> tuple[float | None, int, int]:
    """``(mean, used, total)``: the mean of :func:`apparent_attenuation` over
    the styles that have a value, how many that are and how many styles there are.

    Every style counts once; the result is not weighted by anything.
    """
    values = [a for a in (apparent_attenuation(r, to_extract) for r in rows) if a is not None]
    mean = sum(values) / len(values) if values else None
    return mean, len(values), len(rows)


# --- tool ------------------------------------------------------------------


def table(
    sources: Sequence[str] | None = None, do_fill: bool = False
) -> tuple[list[str], list[dict[str, str]]]:
    """The columns and rows of the sources.

    One edition keeps the columns of the file; several get ``guide`` and
    ``edition`` in front.
    """
    selected = files(sources)
    merged = len(selected) > 1
    columns = (["guide", "edition"] if merged else []) + FILE_COLUMNS
    rows: list[dict[str, str]] = []
    for guide, edition, path in selected:
        for row in read(path):
            if do_fill:
                row = fill(row)
            if merged:
                row = {"guide": guide, "edition": edition, **row}
            rows.append(row)
    return columns, rows


def attenuation_table(
    sources: Sequence[str] | None = None, to_extract: Convert = sg_to_extract
) -> tuple[list[str], list[dict[str, Any]]]:
    """The columns and rows of the mean apparent attenuation of each source."""
    columns = ["guide", "edition", "styles", "of", "mean"]
    rows: list[dict[str, Any]] = []
    for guide, edition, path in files(sources):
        mean, used, total = mean_apparent_attenuation(read(path), to_extract)
        rows.append(
            {
                "guide": guide,
                "edition": edition,
                "styles": used,
                "of": total,
                "mean": "" if mean is None else f"{mean:.4f}",
            }
        )
    return columns, rows


def _write(out: TextIO, columns: list[str], rows: Sequence[dict[str, Any]]) -> None:
    writer = csv.DictWriter(out, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fill and merge the CSV files of beer style ranges.",
        epilog="SOURCE: a guide (bjcp, ba, ebs) or an edition (ba/2026); default all.",
    )
    parser.add_argument("sources", nargs="*", metavar="SOURCE")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fill", action="store_true", help="calculate the unpublished quantities")
    mode.add_argument(
        "--attenuation",
        action="store_true",
        help="write the mean apparent attenuation of each source",
    )
    parser.add_argument(
        "--rbr",
        action="store_true",
        help="with --attenuation: calculate as Shwayder's RBR spreadsheet "
        "(degrees Plato as 259 - 259 / SG)",
    )
    parser.add_argument("-o", "--output", metavar="FILE", help="default: stdout")
    args = parser.parse_args(argv)

    if args.attenuation:
        columns, rows = attenuation_table(
            args.sources, sg_to_extract_simple if args.rbr else sg_to_extract
        )
    else:
        columns, rows = table(args.sources, args.fill)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as out:  # "\n" becomes the system's line end
            _write(out, columns, rows)
    else:
        _write(sys.stdout, columns, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
