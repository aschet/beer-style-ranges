# SPDX-FileCopyrightText: 2026 Thomas Ascher <thomas.ascher@gmx.at>
#
# SPDX-License-Identifier: MIT

import unittest

from bsguide_parser.model import Style
from bsguide_parser.numbers import Parsed, find_ranges, number, parse_range, span


class NumberTest(unittest.TestCase):
    def test_notation(self):
        self.assertEqual(number(".77"), "0.77")
        self.assertEqual(number("1,040"), "1.040")
        self.assertEqual(number("−2.1"), "-2.1")
        self.assertEqual(number("4.0"), "4.0")  # trailing zeros stay

    def test_parse_range(self):
        cases = {
            "1.040-1.050": Parsed("1.040", "1.050"),
            "4.0 – 5.2 %": Parsed("4.0", "5.2"),
            "5 to 7": Parsed("5", "7"),
            "-2.1-2.1": Parsed("-2.1", "2.1"),
            "1.065-1.098+": Parsed("1.065", "1.098", open_upper=True),
            "30+": Parsed("30", ""),
            "> 30": Parsed("30", ""),
            "< 0.5": Parsed("", "0.5"),
            "up to 5": Parsed("", "5"),
            "5": Parsed("5", "5"),
            ".77-2.5": Parsed("0.77", "2.5"),
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(parse_range(text), expected)

    def test_no_range(self):
        for text in ("", "varies", "Variable by type", "n/a"):
            with self.subTest(text):
                self.assertIsNone(parse_range(text))

    def test_ranges_of_variants(self):
        ranges = find_ranges("3.5 - 5.0% (table) 5.0 - 7.0% (standard) 7.0 - 9.5% (super)")
        self.assertEqual(len(ranges), 3)
        self.assertEqual(span(ranges), Parsed("3.5", "9.5"))


class StyleTest(unittest.TestCase):
    def test_row_and_note(self):
        style = Style("Saison", "Strong Belgian Ale")
        style.set("og", "1.048", "1.065")
        style.mark_envelope("abv")
        style.mark_envelope("srm")
        style.mark_open("ibu")
        row = style.row()
        self.assertEqual((row["og_min"], row["og_max"]), ("1.048", "1.065"))
        self.assertEqual(row["ibu_min"], "")
        self.assertEqual(row["note"], "open: ibu; envelope: srm abv")

    def test_unknown_quantity(self):
        with self.assertRaises(ValueError):
            Style("x").set("pH", "4", "5")


if __name__ == "__main__":
    unittest.main()
