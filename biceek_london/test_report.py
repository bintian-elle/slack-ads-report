from datetime import date
from decimal import Decimal
import unittest

from report import TITLE, metrics, render, tracker_rows
from run import reconcile_meta_period
from tracker import HEADERS, SHEETS_EPOCH, tracker_updates


def sample_grid(start, end):
    rows = [["", "", "", "Google ", "", "", "", "Meta"], HEADERS]
    for day in (start, end):
        index = len(rows) + 1
        rows.append([(day-SHEETS_EPOCH).days, f'=TEXT(A{index},"dddd")'])
    return rows + [["", "Monthly Total"]]


class TrackerTest(unittest.TestCase):
    def test_verified_zero_and_missing_meta_remain_distinct(self):
        start = date(2026, 12, 1)
        end = date(2026, 12, 2)
        rows = tracker_rows(start, end, {}, {end: metrics("23.58", 528, 27)},
                            meta_values={end: Decimal("47.16")})
        grid = sample_grid(start, end)
        changes, checks = tracker_updates(grid, rows)
        self.assertTrue(changes)
        self.assertEqual(checks[3, 3], 0)
        self.assertNotIn((3, 7), checks)
        self.assertEqual(checks[4, 7], 23.58)
        self.assertEqual(checks[4, 10], 2)
        self.assertEqual(checks[3, 2], '=IF(COUNT(D3,H3)=0,"",SUM(D3,H3))')
        self.assertIn("SUMPRODUCT(H3:H4,K3:K4)", checks[5, 10])
        self.assertTrue(all(col >= 2 for _, col in checks))

    def test_existing_totals_preserved_and_future_metrics_left_blank(self):
        start = date(2026, 12, 1)
        end = date(2026, 12, 2)
        grid = sample_grid(start, end)
        grid[2].append("=SUM(D3,H3)")
        _, checks = tracker_updates(grid, tracker_rows(start, start, {}, {}))
        self.assertNotIn((3, 2), checks)
        self.assertIn((4, 2), checks)
        self.assertTrue(all(row != 4 or col == 2 for row, col in checks))

    def test_tracker_link_is_bottom_and_mtd_resets(self):
        first = date(2026, 12, 31)
        last = date(2027, 1, 1)
        rows = tracker_rows(first, last, {last: metrics("2.50", 3, 2)}, {first: metrics("11", 17, 1)})
        self.assertEqual(rows[-1][8], Decimal("2.50"))
        payload = render(rows, "https://docs.google.com/spreadsheets/d/london")
        self.assertIn(TITLE, payload["text"])
        self.assertEqual(len(payload["blocks"]), 2)
        self.assertEqual(payload["blocks"][-1]["text"]["text"],
                         "<https://docs.google.com/spreadsheets/d/london|Tracker · Month to date>")

    def test_meta_zero_days_require_matching_account_totals(self):
        first = date(2026, 12, 1)
        active = date(2026, 12, 2)
        end = date(2026, 12, 3)
        totals = metrics("12.00", 80, 5)
        rows = {active: totals}
        with self.assertRaises(ValueError):
            reconcile_meta_period(rows, first, end, metrics("13.00", 90, 7))
        self.assertNotIn(first, rows)
        reconcile_meta_period(rows, first, end, totals)
        self.assertEqual(rows[first], (Decimal(0), 0, 0))

    def test_mtd_roas_is_weighted_and_shows_both_platforms(self):
        day = date(2026, 12, 2)
        rows = tracker_rows(day, day, {day: metrics("20", 25, 3)}, {day: metrics("10", 20, 5)},
                            {day: Decimal("40")}, {day: Decimal("50")})
        text = render(rows, "https://docs.google.com/spreadsheets/d/london")["text"]
        self.assertIn("*MTD Spend:* $30.00 | *MTD ROAS:* 3.00x", text)
        self.assertIn("*Google MTD ROAS:* 2.00x | *Meta MTD ROAS:* 5.00x", text)


if __name__ == "__main__":
    unittest.main()
