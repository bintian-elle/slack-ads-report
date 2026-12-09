from datetime import date
from decimal import Decimal
import unittest

from report import HEADERS, TITLE, metrics, render, sheet_values, tracker_rows, validate_sheet


class TrackerTest(unittest.TestCase):
    def test_verified_zero_and_missing_meta_remain_distinct(self):
        start = date(2026, 12, 1)
        end = date(2026, 12, 2)
        rows = tracker_rows(start, end, {}, {end: metrics("23.58", 528, 27)})
        values = sheet_values(rows)
        self.assertEqual(values[1], [str(start), 0, 0, 0, "", "", "", 0, 0, "No API row"])
        self.assertEqual(values[2], [str(end), 0, 0, 0, 23.58, 528, 27, 23.58, 23.58, "Reported"])
        validate_sheet(values, values)
        with self.assertRaises(ValueError):
            validate_sheet([HEADERS, ["2026-12-02"]], values)

    def test_native_tracker_table_is_bottom_and_mtd_resets(self):
        first = date(2026, 12, 31)
        last = date(2027, 1, 1)
        rows = tracker_rows(first, last, {last: metrics("2.50", 3, 2)}, {first: metrics("11", 17, 1)})
        self.assertEqual(rows[-1][8], Decimal("2.50"))
        payload = render(rows, "https://docs.google.com/spreadsheets/d/london")
        self.assertIn(TITLE, payload["text"])
        table = payload["blocks"][-1]
        self.assertEqual(table["type"], "table")
        self.assertEqual(len(table["rows"]), 2)
        self.assertEqual(table["rows"][1][0]["text"], str(last))


if __name__ == "__main__":
    unittest.main()
