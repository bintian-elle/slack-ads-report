import unittest
from datetime import date
from report_service import format_slack_report
from google_sheets_service import extract_mtd_summary, MTD_SUMMARY_LABELS


class SheetRevenueTargetTests(unittest.TestCase):
    def test_reads_sheet_display_and_appends_without_recalculation(self):
        rows = [[label, '1'] for label in MTD_SUMMARY_LABELS]
        rows.append(['Avg Daily Revenue to Hit', '', '', '$51,082.21'])
        summary = extract_mtd_summary(rows)
        self.assertEqual(summary['avg_daily_revenue_to_hit'], '$51,082.21')
        report = format_slack_report(date(2026, 11, 16), [], mtd_summary=summary)
        self.assertTrue(report.endswith('• *Avg Daily Revenue to Hit:* $51,082.21'))
        self.assertNotIn('Reach $1M', report)
        self.assertIn('*Net Revenue:*', report)
        self.assertIn('*RO system Net Revenue:*', report)
        self.assertIn('*MTD Net Revenue:*', report)
        self.assertIn('*MTD Net Revenue Pacing:*', report)
        self.assertNotIn('*Total Revenue:*', report)

    def test_duplicate_target_fails_instead_of_selecting_wrong_value(self):
        rows = [[label, '1'] for label in MTD_SUMMARY_LABELS]
        rows.extend([['Avg Daily Revenue to Hit', '$1']] * 2)
        with self.assertRaises(LookupError):
            extract_mtd_summary(rows)

    def test_other_month_uses_budget_plan_total_not_actual_total(self):
        rows = [['26 December Budget Plan'], ['', 'Total', '', '', '', '', '$1,018,250.00'],
                ['26 December Actual Pacing'], ['', 'Total', '', '', '', '', '$900,000.00']]
        rows.extend([[label, '1'] for label in MTD_SUMMARY_LABELS])
        rows.extend([['Avg Daily Revenue to Hit', '$51,082.21'], ['Current Facebook Followers', '17,932']])
        report = format_slack_report(date(2026, 12, 16), [], mtd_summary=extract_mtd_summary(rows))
        self.assertIn('*Current Followers:* 17,932', report)
        self.assertIn('*MTD Follower Growth:* 1', report)
        self.assertIn('*Search Spend:*', report)
        self.assertIn('*Demand Gen Spend:*', report)
        self.assertTrue(report.endswith('• *Avg Daily Revenue to Hit $1,018,250:* $51,082.21'))
