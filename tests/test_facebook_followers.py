import unittest
from datetime import date
from google_sheets_service import extract_mtd_summary, MTD_SUMMARY_LABELS
from report_service import format_slack_report
from unittest.mock import Mock, patch
from facebook_followers_service import fetch_followers, sync_followers


class FacebookFollowersTests(unittest.TestCase):
    def responses(self, values):
        return [Mock(ok=True, json=Mock(return_value=p)) for p in [
            {'data': [{'id': '680910961767969', 'access_token': 'page-secret'}]},
            {'followers_count': 17901},
            {'data': [{'values': values}]}]]

    def test_api_end_time_maps_to_previous_report_day(self):
        values = [{'end_time': '2026-11-02T08:00:00+0000', 'value': 4}]
        with patch('facebook_followers_service.requests.get', side_effect=self.responses(values)):
            total, daily = fetch_followers('secret', date(2026, 11, 1))
        self.assertEqual(total, 17901)
        self.assertEqual(daily, {date(2026, 11, 1): 4})

    def test_missing_days_are_not_treated_as_zero(self):
        with patch('facebook_followers_service.requests.get', side_effect=self.responses([])):
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                fetch_followers('secret', date(2026, 11, 1))

    def test_total_is_read_from_sheet_and_shown_after_engagement(self):
        rows = [[label, '0'] for label in MTD_SUMMARY_LABELS]
        rows.append(['Current Facebook Followers', '17,901'])
        summary = extract_mtd_summary(rows)
        summary['daily_followers'] = '4'
        self.assertEqual(summary['current_followers'], '17,901')
        report = format_slack_report(date(2026, 11, 16), [], mtd_summary=summary)
        self.assertIn('*Engagement:* - | *Current Followers:* 17,901(+4)', report)

    def test_raw_total_is_grouped_for_slack(self):
        rows = [[label, '0'] for label in MTD_SUMMARY_LABELS]
        rows.append(['Current Facebook Followers', 17973])
        self.assertEqual(extract_mtd_summary(rows)['current_followers'], '17,973')

    def test_missing_total_is_created_above_growth_without_touching_other_cells(self):
        self.check_monthly_sheet([], [])

    def test_formula_in_target_is_not_overwritten_even_if_it_displays_blank(self):
        self.check_monthly_sheet([], [['=""']], occupied=True)

    def check_monthly_sheet(self, previous_row, formula_values, occupied=False):
        day = date(2026, 12, 1)
        rows = [['Actual Pacing'], ['Date'] + [''] * 22 + ['Follower'],
                ['12/1/2026'], previous_row, [''] * 35 + ['MTD Follower Growth', '0']]
        sheets = Mock(base_url='https://example.test')
        sheets.list_tab_titles.return_value = ['26 Dec - Budget Pacing']
        sheets._read_tab_rows.return_value = rows
        sheets._json_response.side_effect = lambda response, action: response
        title = "'26 Dec - Budget Pacing'"
        sheets.session.get.side_effect = [{'values': formula_values},
                                         {'sheets': [{'properties': {'title': '26 Dec - Budget Pacing', 'sheetId': 42}}]},
                                         {'values': [[12]]},
                                         {'values': [['Current Facebook Followers', 17973]]}]
        with patch('facebook_followers_service.fetch_followers', return_value=(17973, {day: 12})):
            if occupied:
                with self.assertRaisesRegex(ValueError, 'not empty'):
                    sync_followers(sheets, 'secret', day)
                sheets.session.post.assert_not_called()
                return
            self.assertEqual(sync_followers(sheets, 'secret', day), (17973, 12))
        self.assertEqual(sheets.session.post.call_args.kwargs['json']['data'], [
            {'range': title + '!X3', 'values': [[12]]},
            {'range': title + '!AJ4:AK4', 'values': [['Current Facebook Followers', 17973]]},
        ])
        format_request = sheets.session.post.call_args_list[0].kwargs['json']['requests'][0]['repeatCell']
        self.assertEqual(format_request['range'], {
            'sheetId': 42, 'startRowIndex': 3, 'endRowIndex': 4,
            'startColumnIndex': 36, 'endColumnIndex': 37,
        })
        self.assertEqual(format_request['cell']['userEnteredFormat']['numberFormat'],
                         {'type': 'NUMBER', 'pattern': '#,##0'})
