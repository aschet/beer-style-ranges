# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

"""The conversion of synthetic documents.

The documents are written here, with invented styles and numbers, in the
layout of the three guides, so that the conversion is tested without the
guides themselves. Every expected value is taken from the text below.
"""

import contextlib
import csv
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

from bsguide_parser import ba
from bsguide_parser.__main__ import main
from bsguide_parser.identify import identify
from bsguide_parser.model import COLUMNS

# --- a minimal PDF writer ---------------------------------------------------


def write_pdf(path: Path, pages: list[list[str]]) -> None:
    """One line of text per string, top down, in the given order."""

    def literal(text: str) -> bytes:
        data = text.encode("cp1252")
        escaped = data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
        return b"(" + escaped + b")"

    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for number, lines in enumerate(pages):
        content = b"BT /F1 10 Tf 12 TL 50 800 Td\n"
        content += b"".join(literal(line) + b" Tj T*\n" for line in lines) + b"ET"
        # a wide page: the lines of the statistics are long
        resources = "<< /Font << /F1 3 0 R >> >>"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 2000 842] /Resources {resources} "
            f"/Contents {5 + 2 * number} 0 R >>".encode()
        )
        objects.append(
            f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream"
        )
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    path.write_bytes(bytes(out))


# --- the documents ------------------------------------------------------------

BJCP = [
    [
        "BEER JUDGE CERTIFICATION PROGRAM",
        "2021 STYLE GUIDELINES",
        "Synthetic test document",
        "Copyright of nobody",
    ],
    [
        "Contents",
        "1. TEST LAGER ........ 3",
        "1A. Alpha Lager ........ 3",
        "1B. Beta Lager ........ 3",
        "2. EXAMPLE ALE ........ 4",
        "2A. Gamma Ale ........ 4",
        "2B. Delta Ale ........ 5",
        "2C. Epsilon Ale ........ 5",
        "3. SPECIMEN BEER ........ 6",
        "3A. Zeta Special ........ 6",
        "3G. Theta Special ........ 6",
        "Historical Beer: Imaginary Gose ........ 6",
        "Historical Beer: Faux Kellerbier ........ 7",
        "Variant Beer: Mock Amber ........ 7",
        "4. LONE BEER ........ 7",
        "40. MEAD SAMPLE ........ 8",
        "40A. Eta Mead ........ 8",
        "APPENDIX B: LOCAL STYLES ........ 9",
        "X1. Local Mock Ale ........ 9",
        "X2. Other Local Ale ........ 9",
    ],
    [
        "1. TEST LAGER",
        "1A. Alpha Lager",
        "Overall Impression: A test lager with a clear, light-",
        "bodied character. The word light-bodied is spelled whole here.",
        "Aroma: An invented aroma of a bro-",
        "ken word. The word broken is spelled whole in this document.",
        "Vital Statistics: OG: 1.040 – 1.050",
        "IBUs: 15 – 25 FG: 1.008 – 1.012",
        "SRM: 3 – 5 ABV: 4.5 – 5.5%",
        "Commercial Examples: Invented Brewery Alpha, Imaginary Works Pale SRM 40",
        "Tags: standard-strength, pale-colour",
        "1B. Beta Lager",
        "Vital Statistics: OG: 1.060 – 1.075+ FG: 1.014 – 1.020+",
        "IBUs: 30 – 45",
        "ABV: 6.0 –",
        "7.5%",
        "Commercial Examples: Invented Brewery Beta",
        "SRM: 18 – 26",
        "Tags: strong-beer",
        "Synthetic Test Guide - 3",
    ],
    [
        "2. EXAMPLE ALE",
        "2A. Gamma Ale",
        "Vital Statistics: OG: 1.044 – 1.052 FG: 1.010 – 1.014",
        "IBUs 25 – 40",
        "SRM: 8 – 14",
        "ABV: 4.5 – 5.5%",
        "2B. Delta Ale",
        "Vital Statistics: OG: 1.048 – 1.065 FG: 1.002 – 1.008",
        "IBUs: 20 – 35",
        "SRM: 5 – 8 (pale) ABV: 3.5 – 4.5% (table)",
        "15 – 22 (dark) 5.0 – 9.5% (strong)",
        "2C. Epsilon Ale",
        "Vital Statistics: OG: 1.036 – 1.044",
        "IBUs: 20 – 30 (most are 22 – 28)",
        "FG: 1.008 – 1.012",
        "SRM: 4 – 6",
        "ABV: 3.8 – 4.4% BJCP Beer Style Guidelines",
        "Commercial Examples: None",
        "Comments: Epsilon is a remark-only style.",
        "Synthetic Test Guide - 4",
    ],
    [
        "3. SPECIMEN BEER",
        "3A. Zeta Special",
        "Vital Statistics: Varies with the base beer style.",
        "Historical Beer: Imaginary Gose",
        "An invented introduction to the sub-style.",
        "Vital Statistics: OG: 1.036 – 1.056",
        "FG: 1.008 – 1.010",
        "IBUs: 5 – 12",
        "SRM: 3 – 4",
        "ABV: 4.2 – 4.8%",
        "Variant Beer: Mock Amber",
        "A variant that is described within the style above, without statistics.",
        "Historical Beer: Faux Kellerbier",
        "Vital Statistics: Same as base style.",
        "Commercial Examples: Invented Brewery Gamma",
        "3G. Theta Special",
        "Vital Statistics: OG: 1.030 – 1.036",
        "IBUs: 8 – 10 FG: 1.006 – 1.010",
        "SRM: 2 – 3 ABV: 3.0 – 3.4%",
        "4. LONE BEER",
        "Overall Impression: A style of a category without letters.",
        "Vital Statistics: OG: 1.070 – 1.080",
        "IBUs: 40 – 50 FG: 1.012 – 1.016",
        "SRM: 10 – 14 ABV: 7.0 – 8.0%",
        "40. MEAD SAMPLE",
        "40A. Eta Mead",
        "Vital Statistics: OG: 1.100 – 1.120",
        "APPENDIX A",
        "OG: 1.999 – 2.000",
        "APPENDIX B: LOCAL STYLES",
        "Argentine Styles",
        "X1. Local Mock Ale",
        "Suggested style placement: Category 1",
        "Overall Impression: A style of the appendix.",
        "Vital Statistics:",
        "OG: 1.040 – 1.046",
        "IBU: 15 – 20 FG: 1.008 – 1.012",
        "SRM: 3 – 5 ABV: 4.0% – 4.6%",
        "Commercial Examples: Invented Brewery Local",
        "Italian Styles",
        "X2. Other Local Ale",
        "Overall Impression: Another style of the appendix.",
        "Vital Statistics: OG: 1.050 – 1.056",
        "IBUs: 25 – 30 FG: 1.010 – 1.014",
        "SRM: 6 – 8 ABV: 5.0 – 5.6%",
        "Synthetic Test Guide - 5",
    ],
]

BA = [
    ["Brewers Association", "2030 Beer Style Guidelines", "Synthetic test document"],
    [
        "Contents",
        "Ale Styles ........ 3",
        "Imaginary Origin Ale Styles ........ 3",
        "Test Pale Ale ........ 3",
        "Fictional Brown Ale ........ 4",
        "Variable Ale ........ 4",
        "Lager Styles ........ 5",
        "Sample Origin Lager Styles ........ 5",
        "Imaginary-Style Mock Pilsener ........ 5",
        "Hybrid/Mixed Lagers or Ales ........ 6",
        "Specimen Wheat Beer ........ 6",
    ],
    [
        "Test Pale Ale",
        "An invented description of the pale ale. It has a bro-",
        "ken word.",
        "• Original Gravity (SG) 1.044-1.050 (11.0-12.4 °Plato) "
        "• Apparent Extract/Final Gravity (SG) 1.008-1.012 (2.1-3.1 °Plato)",
        "• Alcohol by Weight (Volume) 3.8-4.5% (4.7-5.6%) "
        "• Hop Bitterness (IBU) 25-40 • Color SRM (EBC) 5-10 (10-20 EBC)",
        "Absent Entry Ale",
        "A heading that the table of contents lacks. The word broken is spelled whole.",
        "• Original Gravity (SG) 1.046-1.052 (11.5-12.8 °Plato) "
        "• Apparent Extract/Final Gravity (SG) 1.010-1.014 (2.6-3.6 °Plato)",
        "• Alcohol by Weight (Volume) 4.0-4.8% (5.0-6.0%) "
        "• Hop Bitterness (IBU) 20-30 • Color SRM (EBC) 6-9 (12-18 EBC)",
        "Fictional Brown Ale",
        "Color: Invented brown",
        "Body: Invented medium",
        "Additional notes: A note that goes",
        "on in a second line.",
        "• Original Gravity (SG) 1.050+ (12.4+ °Plato) "
        "• Apparent Extract/Final Gravity (SG) 0.998-1.004 (minus 0.5-1.0 °Plato)",
        "• Alcohol by Weight (Volume) 4.8-6.0% (6.0-7.5%) • Hop Bitterness (IBU) 20-",
        "4",  # page number
    ],
    [
        "35 • Color SRM (EBC) 15-25 (30-50 EBC)",
        "Variable Ale",
        "A description before statistics that vary.",
        "• Original Gravity (SG) varies • Apparent Extract/Final Gravity (SG) varies "
        "• Alcohol by Weight (Volume) varies • Hop Bitterness (IBU) varies "
        "• Color SRM (EBC) varies",
        "Imaginary-Style Mock",
        "Pilsener",
        "A lager with a wrapped name.",
        "• Original Gravity (SG) 1.040-1.046 (10.0-11.4 °Plato) "
        "• Apparent Extract/Final Gravity (SG) 1.006-1.010 (1.5-2.6 °Plato)",
        "• Alcohol by Weight (Volume) <3.9% (<4.9%) "
        "• Hop Bitterness (IBU) 40-30 • Color SRM (EBC) 2-4 (4-8 EBC)",
        "Specimen Wheat Beer",
        "The last style of the document.",
        "• Original Gravity (SG) 1.036-1.050 (9.0-12.4 °Plato) "
        "• Apparent Extract/Final Gravity (SG) 1.004-1.016 (1.0-4.1 °Plato)",
        "• Alcohol by Weight (Volume) 3.0-4.0% (3.8-5.1%) "
        "• Hop Bitterness (IBU) 10-35 • Color SRM (EBC) 2-10+",
        "(4-20+ EBC)",  # the second unit on a line of its own
    ],
]

EBS = [
    [
        "Category Description 2030 – Page 1",
        "European Beer Star 2030",
        "Synthetic test document",
    ],
    [
        "Categories 2030",
        "01 Imaginary Pilsner",
        "02 Specimen Dark Ale",
        "03 Sample Weizen",
        "I Invented Special",
        "Category Description 2030 – Page 2",
    ],
    [
        "European Beer Star 2030",
        "01 Imaginary Pilsner",
        "Analytics",
        "Original gravity: 11.0 – 12.5 °Plato",
        "Apparent extract: 2.0 – 3.0 °Plato",
        "Alcohol: 4.4 – 5.2 % by volume",
        "3.5 – 4.1 % by weight",
        "Bitterness: 25 – 40 IBU",
        "Colour: 5 – 9 EBC",
        "      o Invented Example One",
        "      o Invented Example Two",
        "Description",
        "Bottom fermented",
        "A description that stays",
        "in lines as printed.",
        "Category Description 2030 – Page 3",
    ],
    [
        "02 Specimen Dark Ale NEW",
        "Analytik",
        "Gravity: 12,0 – 13,5 °Plato",
        "Extract apparent: 2,5 – 3,5 °Plato",
        "Alkohol: 5,0 – 5,8 % Vol.",
        "4,0 – 4,6 % Gew.",
        "Bittere: 18 – 28 IBU",
        "Colour: 40 – 70 EBC",
        "Beschreibung",
        "Eine erfundene Beschreibung.",
        "Category Description 2030 – Page 4",
    ],
    [
        "03 „Sample“ Weizen",
        "Analytics",
        "Original gravity: 11.0 – 12.0 °Plato",
        "Alcohol: 5.0 – 8.5.0 % by volume",
        "Colour: 8 – 16 EBC",
        "Description",
        "An invented description.",
        "Category Description 2030 – Page 5",
    ],
    [
        "I Invented Special",
        "Analytics",
        "Gravity: < 7.0 °Plato",
        "Alcohol: 0.0 – 0.5 % by volume",
        "Bitterness: up to 10 IBU",
        "Description",
        "An invented description.",
        "Category Description 2030 – Page 6",
    ],
]

OTHER = [["An invented document that belongs to no guide."]]
UNSUPPORTED = [["BEER JUDGE CERTIFICATION PROGRAM", "2030 STYLE GUIDELINES"]]
# the oldest edition names only the date of its revision
BJCP_1999 = [["Beer Judge Certification Program", "Guide to Beer Styles", "Revised 8/9/99"]]


@pytest.fixture(scope="module")
def pdfs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    directory = tmp_path_factory.mktemp("pdfs")
    documents = {
        "bjcp": BJCP,
        "ba": BA,
        "ebs": EBS,
        "other": OTHER,
        "unsupported": UNSUPPORTED,
        "bjcp1999": BJCP_1999,
    }
    paths = {name: directory / f"{name}.pdf" for name in documents}
    for name, pages in documents.items():
        write_pdf(paths[name], pages)
    return paths


def extract(pdf: Path, tmp_path: Path) -> dict[str, dict[str, str]]:
    """The filled columns of every style of the conversion, by name, in order."""
    target = tmp_path / "out.csv"
    assert main([str(pdf), str(target)]) == 0
    with open(target, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == list(COLUMNS)
        rows = list(reader)
    styles = {row["name"]: {k: v for k, v in row.items() if v and k != "name"} for row in rows}
    assert len(styles) == len(rows)  # no name twice
    return styles


def bounds(**ranges: str) -> dict[str, str]:
    """``og="1.040:1.050"`` -> the columns og_min and og_max (empty side: ``"1.050:"``)."""
    columns = {}
    for quantity, text in ranges.items():
        low, _, high = text.partition(":")
        if low:
            columns[f"{quantity}_min"] = low
        if high:
            columns[f"{quantity}_max"] = high
    return columns


# --- identification -------------------------------------------------------------


def test_identify(pdfs: dict[str, Path]) -> None:
    assert identify(pdfs["bjcp"]) == ("bjcp", "2021")
    assert identify(pdfs["ba"]) == ("ba", "2030")
    assert identify(pdfs["ebs"]) == ("ebs", "2030")
    assert identify(pdfs["bjcp1999"]) == ("bjcp", "1999")


def test_identify_with_guide(pdfs: dict[str, Path]) -> None:
    assert identify(pdfs["ba"], "ba") == ("ba", "2030")
    with pytest.raises(ValueError, match="BJCP"):
        identify(pdfs["ba"], "bjcp")


@pytest.mark.parametrize("name", ["other", "unsupported"])
def test_identify_rejects(pdfs: dict[str, Path], name: str) -> None:
    with pytest.raises(ValueError, match="not a supported edition"):
        identify(pdfs[name])


# --- the guides -----------------------------------------------------------------


def test_bjcp(pdfs: dict[str, Path], tmp_path: Path) -> None:
    assert extract(pdfs["bjcp"], tmp_path) == {
        "Alpha Lager": {
            "group": "Test Lager",
            **bounds(og="1.040:1.050", fg="1.008:1.012", ibu="15:25", srm="3:5", abv="4.5:5.5"),
        },
        # a+ is no upper limit; the value continues in the next line; the colour
        # is printed after the commercial examples
        "Beta Lager": {
            "group": "Test Lager",
            **bounds(og="1.060:1.075", fg="1.014:1.020", ibu="30:45", srm="18:26", abv="6.0:7.5"),
            "note": "open: og fg",
        },
        "Gamma Ale": {
            "group": "Example Ale",
            **bounds(og="1.044:1.052", fg="1.010:1.014", ibu="25:40", srm="8:14", abv="4.5:5.5"),
        },
        # a table with the variants of a style
        "Delta Ale": {
            "group": "Example Ale",
            **bounds(og="1.048:1.065", fg="1.002:1.008", ibu="20:35", srm="5:22", abv="3.5:9.5"),
            "note": "envelope: srm abv",
        },
        # a remark in parentheses is no variant
        "Epsilon Ale": {
            "group": "Example Ale",
            **bounds(og="1.036:1.044", fg="1.008:1.012", ibu="20:30", srm="4:6", abv="3.8:4.4"),
        },
        "Zeta Special": {"group": "Specimen Beer"},
        "Historical Beer: Imaginary Gose": {
            "group": "Specimen Beer",
            **bounds(og="1.036:1.056", fg="1.008:1.010", ibu="5:12", srm="3:4", abv="4.2:4.8"),
        },
        "Historical Beer: Faux Kellerbier": {"group": "Specimen Beer"},
        # the letter of a style can be any letter
        "Theta Special": {
            "group": "Specimen Beer",
            **bounds(og="1.030:1.036", fg="1.006:1.010", ibu="8:10", srm="2:3", abv="3.0:3.4"),
        },
        # a category without styles with letters is a style of its own
        "Lone Beer": {
            "group": "Lone Beer",
            **bounds(og="1.070:1.080", fg="1.012:1.016", ibu="40:50", srm="10:14", abv="7.0:8.0"),
        },
        # the local styles of the appendix belong to the data set
        "Local Mock Ale": {
            "group": "Local Styles",
            **bounds(og="1.040:1.046", fg="1.008:1.012", ibu="15:20", srm="3:5", abv="4.0:4.6"),
        },
        "Other Local Ale": {
            "group": "Local Styles",
            **bounds(og="1.050:1.056", fg="1.010:1.014", ibu="25:30", srm="6:8", abv="5.0:5.6"),
        },
        # not in the data set: the variant without statistics, mead, the appendix lists
    }


def test_ba(pdfs: dict[str, Path], tmp_path: Path) -> None:
    ale, lager = "Imaginary Origin Ale Styles", "Sample Origin Lager Styles"
    expected = {
        "Test Pale Ale": {
            "group": ale,
            **bounds(
                og="1.044:1.050",
                oe="11.0:12.4",
                fg="1.008:1.012",
                ae="2.1:3.1",
                abw="3.8:4.5",
                abv="4.7:5.6",
                ibu="25:40",
                srm="5:10",
                ebc="10:20",
            ),
        },
        # an open maximum, a negative bound, a statistic that goes on after a page break
        "Fictional Brown Ale": {
            "group": ale,
            **bounds(
                og="1.050:",
                oe="12.4:",
                fg="0.998:1.004",
                ae="-0.5:1.0",
                abw="4.8:6.0",
                abv="6.0:7.5",
                ibu="20:35",
                srm="15:25",
                ebc="30:50",
            ),
        },
        "Variable Ale": {"group": ale},
        # a name over two lines, upper limits, bounds printed in reverse order
        "Imaginary-Style Mock Pilsener": {
            "group": lager,
            **bounds(
                og="1.040:1.046",
                oe="10.0:11.4",
                fg="1.006:1.010",
                ae="1.5:2.6",
                abw=":3.9",
                abv=":4.9",
                ibu="30:40",
                srm="2:4",
                ebc="4:8",
            ),
        },
        "Specimen Wheat Beer": bounds(
            og="1.036:1.050",
            oe="9.0:12.4",
            fg="1.004:1.016",
            ae="1.0:4.1",
            abw="3.0:4.0",
            abv="3.8:5.1",
            ibu="10:35",
            srm="2:10",
            ebc="4:20",
        )
        # a-b+ is no upper limit, in both units
        | {"note": "open: srm ebc"},
    }
    assert extract(pdfs["ba"], tmp_path) == expected


def test_ba_style_missing_in_the_table_of_contents(pdfs: dict[str, Path], tmp_path: Path) -> None:
    with mock.patch.dict(ba.NOT_IN_TOC, {"2030": ("Absent Entry Ale",)}):
        styles = extract(pdfs["ba"], tmp_path)
    assert list(styles)[:3] == ["Test Pale Ale", "Absent Entry Ale", "Fictional Brown Ale"]
    assert styles["Absent Entry Ale"] == {
        "group": "Imaginary Origin Ale Styles",
        **bounds(
            og="1.046:1.052",
            oe="11.5:12.8",
            fg="1.010:1.014",
            ae="2.6:3.6",
            abw="4.0:4.8",
            abv="5.0:6.0",
            ibu="20:30",
            srm="6:9",
            ebc="12:18",
        ),
    }


def test_ebs(pdfs: dict[str, Path], tmp_path: Path) -> None:
    assert extract(pdfs["ebs"], tmp_path) == {
        "Imaginary Pilsner": bounds(
            oe="11.0:12.5", ae="2.0:3.0", abv="4.4:5.2", abw="3.5:4.1", ibu="25:40", ebc="5:9"
        ),
        # German labels and decimal commas; the mark NEW is no part of the name
        "Specimen Dark Ale": bounds(
            oe="12.0:13.5", ae="2.5:3.5", abv="5.0:5.8", abw="4.0:4.6", ibu="18:28", ebc="40:70"
        ),
        # quotation marks, a misprint (8.5.0) and missing quantities
        "Sample Weizen": bounds(oe="11.0:12.0", abv="5.0:8.5", ebc="8:16"),
        # a Roman numeral, an upper limit and "up to"
        "Invented Special": bounds(oe=":7.0", abv="0.0:0.5", ibu=":10"),
    }


# --- command line ---------------------------------------------------------------


def test_standard_output(pdfs: dict[str, Path]) -> None:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        assert main([str(pdfs["ebs"])]) == 0
    lines = out.getvalue().splitlines()
    assert lines[0] == ",".join(COLUMNS)
    assert len(lines) == 5  # the header and four styles


def test_guide_option(pdfs: dict[str, Path], tmp_path: Path) -> None:
    assert main(["--guide", "ba", str(pdfs["ba"]), str(tmp_path / "ba.csv")]) == 0
    with pytest.raises(SystemExit):
        main(["--guide", "bjcp", str(pdfs["ba"]), str(tmp_path / "wrong.csv")])


@pytest.mark.parametrize("name", ["other", "unsupported"])
def test_unrecognised_document(pdfs: dict[str, Path], tmp_path: Path, name: str) -> None:
    with pytest.raises(SystemExit) as raised:
        main([str(pdfs[name]), str(tmp_path / "x.csv")])
    assert raised.value.code == 2
    assert not (tmp_path / "x.csv").exists()


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        main([str(tmp_path / "missing.pdf")])
    assert raised.value.code == 2


# --- JSON -----------------------------------------------------------------------


def convert_json(pdf: Path, tmp_path: Path) -> dict[str, Any]:
    target = tmp_path / "out.json"
    assert main(["--format", "json", str(pdf), str(target)]) == 0
    document: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    return document


def test_json_bjcp(pdfs: dict[str, Path], tmp_path: Path) -> None:
    document = convert_json(pdfs["bjcp"], tmp_path)
    assert (document["guide"], document["edition"]) == ("bjcp", "2021")
    styles = {style["name"]: style for style in document["styles"]}
    assert len(styles) == len(document["styles"]) == 12

    alpha = styles["Alpha Lager"]
    assert alpha["group"] == "Test Lager"
    assert alpha["ranges"] == {
        "og": {"min": "1.040", "max": "1.050"},
        "fg": {"min": "1.008", "max": "1.012"},
        "ibu": {"min": "15", "max": "25"},
        "srm": {"min": "3", "max": "5"},
        "abv": {"min": "4.5", "max": "5.5"},
    }
    # one text, a paragraph for each label; a broken word is joined, a hyphenated
    # compound keeps its hyphen; the vital statistics are no text and the running
    # footer is no part of the last label; the tags are left out and the examples
    # are a field of their own
    assert alpha["description"] == (
        "Overall Impression: A test lager with a clear, light-bodied character. "
        "The word light-bodied is spelled whole here.\n"
        "Aroma: An invented aroma of a broken word. "
        "The word broken is spelled whole in this document."
    )
    assert alpha["examples"] == "Invented Brewery Alpha, Imaginary Works Pale SRM 40"

    # the open bounds and the variants are flags of the range
    assert styles["Beta Lager"]["ranges"]["og"] == {
        "min": "1.060",
        "max": "1.075",
        "open_upper": True,
    }
    assert styles["Beta Lager"]["ranges"]["fg"]["open_upper"] is True
    assert "open_upper" not in styles["Beta Lager"]["ranges"]["ibu"]
    assert "description" not in styles["Beta Lager"]
    assert styles["Beta Lager"]["examples"] == "Invented Brewery Beta"
    assert styles["Delta Ale"]["ranges"]["srm"] == {"min": "5", "max": "22", "envelope": True}
    assert styles["Delta Ale"]["ranges"]["abv"] == {"min": "3.5", "max": "9.5", "envelope": True}

    epsilon = styles["Epsilon Ale"]
    assert epsilon["description"] == "Comments: Epsilon is a remark-only style."
    assert "examples" not in epsilon
    assert styles["Zeta Special"]["ranges"] == {}
    assert not {"description", "examples"} & set(styles["Zeta Special"])
    gose = styles["Historical Beer: Imaginary Gose"]
    assert gose["description"] == "An invented introduction to the sub-style."
    assert (
        styles["Lone Beer"]["description"]
        == "Overall Impression: A style of a category without letters."
    )
    local = styles["Local Mock Ale"]
    assert local["description"] == (
        "Suggested style placement: Category 1\nOverall Impression: A style of the appendix."
    )
    assert local["examples"] == "Invented Brewery Local"
    kellerbier = styles["Historical Beer: Faux Kellerbier"]
    assert kellerbier["examples"] == "Invented Brewery Gamma"
    assert "description" not in kellerbier


def test_json_ba(pdfs: dict[str, Path], tmp_path: Path) -> None:
    styles = {s["name"]: s for s in convert_json(pdfs["ba"], tmp_path)["styles"]}
    assert styles["Test Pale Ale"]["description"] == (
        "An invented description of the pale ale. It has a broken word."
    )
    # lines that begin with a label are paragraphs with their label
    brown = styles["Fictional Brown Ale"]
    assert brown["description"] == (
        "Color: Invented brown\n"
        "Body: Invented medium\n"
        "Additional notes: A note that goes on in a second line."
    )
    assert "examples" not in brown
    assert brown["ranges"]["og"] == {"min": "1.050"}
    assert brown["ranges"]["ae"] == {"min": "-0.5", "max": "1.0"}
    assert styles["Variable Ale"]["description"] == "A description before statistics that vary."
    assert styles["Imaginary-Style Mock Pilsener"]["description"] == "A lager with a wrapped name."
    assert styles["Specimen Wheat Beer"]["description"] == "The last style of the document."
    wheat = styles["Specimen Wheat Beer"]["ranges"]
    assert wheat["srm"] == {"min": "2", "max": "10", "open_upper": True}
    assert wheat["ebc"] == {"min": "4", "max": "20", "open_upper": True}
    assert "open_upper" not in wheat["ibu"]


def test_json_ebs(pdfs: dict[str, Path], tmp_path: Path) -> None:
    styles = {s["name"]: s for s in convert_json(pdfs["ebs"], tmp_path)["styles"]}
    # the lines of the guide stay lines; the running footer is left out
    pilsner = styles["Imaginary Pilsner"]
    assert (
        pilsner["description"] == "Bottom fermented\nA description that stays\nin lines as printed."
    )
    assert pilsner["examples"] == "Invented Example One, Invented Example Two"
    assert styles["Specimen Dark Ale"]["description"] == "Eine erfundene Beschreibung."
    assert styles["Sample Weizen"]["description"] == "An invented description."
    assert styles["Invented Special"]["description"] == "An invented description."
    assert "examples" not in styles["Invented Special"]
    assert styles["Invented Special"]["ranges"] == {
        "oe": {"max": "7.0"},
        "ibu": {"max": "10"},
        "abv": {"min": "0.0", "max": "0.5"},
    }


def test_json_without_description(pdfs: dict[str, Path], tmp_path: Path) -> None:
    target = tmp_path / "out.json"
    assert main(["--format", "json", "--no-description", str(pdfs["bjcp"]), str(target)]) == 0
    styles = json.loads(target.read_text(encoding="utf-8"))["styles"]
    assert all(set(style) == {"name", "group", "ranges"} for style in styles)
    assert styles[0]["ranges"]["og"] == {"min": "1.040", "max": "1.050"}


def test_no_description_needs_json(pdfs: dict[str, Path]) -> None:
    with contextlib.redirect_stderr(io.StringIO()), pytest.raises(SystemExit):
        main(["--no-description", str(pdfs["bjcp"])])


def test_json_to_standard_output(pdfs: dict[str, Path]) -> None:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        assert main(["--format", "json", str(pdfs["ebs"])]) == 0
    assert json.loads(out.getvalue())["guide"] == "ebs"
