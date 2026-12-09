import unittest
from datetime import date
from unittest.mock import Mock
from report_service import format_slack_report
from google_sheets_service import GoogleSheetsService, extract_mtd_summary, MTD_SUMMARY_LABELS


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

    def test_december_report_uses_net_labels_and_links_matching_pacing_tab_last(self):
        sheet = GoogleSheetsService.__new__(GoogleSheetsService)
        sheet.spreadsheet_id = 'pacing-book'
        sheet.base_url = 'https://example.test'
        sheet.session = Mock()
        sheet.session.get.return_value = Mock(ok=True, json=Mock(return_value={'sheets': [
            {'properties': {'title': '26 Nov - Budget Pacing', 'sheetId': 101}},
            {'properties': {'title': '26 Dec - Budget Pacing', 'sheetId': 202}},
        ]}))
        sheet._read_tab_rows = Mock(return_value=[
            ['26 December Actual Pacing'], ['12/8/2026'],
            *[[label, '1'] for label in MTD_SUMMARY_LABELS],
            ['Avg Daily Revenue to Hit', '$51,082.21'],
        ])
        day = date(2026, 12, 8)
        report = format_slack_report(day, [], mtd_summary=sheet.read_mtd_summary(day))
        self.assertIn('*Net Revenue:*', report)
        self.assertIn('*RO system Net Revenue:*', report)
        self.assertIn('*MTD Net Revenue Pacing:*', report)
        self.assertEqual(report.splitlines()[-1],
                         '<https://docs.google.com/spreadsheets/d/pacing-book/edit#gid=202|Pacing Sheet>')
