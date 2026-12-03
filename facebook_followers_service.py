"""Independent Facebook Page follower reads; never replace the Ads token."""

from datetime import datetime, timedelta
import re
from urllib.parse import quote
import requests

from google_sheets_service import select_budget_pacing_tab, locate_actual_pacing_row, _quoted_range

CURRENT_FOLLOWERS_LABEL = 'Current Facebook Followers'
MTD_FOLLOWERS_LABEL = 'MTD Follower Growth'


def fetch_followers(token, report_date):
    base = 'https://graph.facebook.com/v25.0/'
    def read(path, params, access_token):
        response = requests.get(base + path, params=dict(params, access_token=access_token), timeout=30)
        payload = response.json()
        if not response.ok or 'error' in payload:
            # Do not log responses or paging URLs containing credentials.
            raise RuntimeError('Facebook followers API request failed')
        return payload

    pages = read('me/accounts', {'fields': 'id,access_token', 'limit': 100}, token)
    page_token = next(p['access_token'] for p in pages.get('data', []) if p['id'] == '680910961767969')
    current = read('680910961767969', {'fields': 'followers_count'}, page_token)['followers_count']
    payload = read('680910961767969/insights', {
        'metric': 'page_daily_follows_unique', 'period': 'day',
        'since': str(report_date.replace(day=1)), 'until': str(report_date + timedelta(days=1)),
    }, page_token)
    daily = {datetime.strptime(v['end_time'], '%Y-%m-%dT%H:%M:%S%z').date() - timedelta(days=1): v['value']
             for metric in payload.get('data', []) for v in metric.get('values', [])}
    expected = [report_date.replace(day=d) for d in range(1, report_date.day + 1)]
    if any(d not in daily for d in expected):
        raise RuntimeError('Facebook followers data incomplete; existing Sheet values retained')
    return current, {d: daily[d] for d in expected}


def sync_followers(sheets, token, report_date):
    current, daily = fetch_followers(token, report_date)
    tab = select_budget_pacing_tab(sheets.list_tab_titles(), report_date)
    rows = sheets._read_tab_rows(tab)
    def find_label(label):
        return [(r + 1, c) for r, row in enumerate(rows) for c, value in enumerate(row)
                if str(value).strip().casefold() == label.casefold()]

    labels = find_label(CURRENT_FOLLOWERS_LABEL)
    if len(labels) > 1:
        raise ValueError('Multiple Current Facebook Followers labels')
    actual_header = locate_actual_pacing_row(rows, report_date.replace(day=1)) - 2
    if len(rows[actual_header]) <= 23 or str(rows[actual_header][23]).strip().lower() not in ('follower', 'followers', 'fb followers', 'new follower', 'new followers'):
        raise ValueError('Unexpected X column header; no follower writes made')
    # Existing summary layout: adjacent value follows label, e.g. AJ:AK.
    def letter(index):
        result = ''
        while index:
            index, rem = divmod(index - 1, 26)
            result = chr(65 + rem) + result
        return result
    data = [{'range': _quoted_range(tab, f'X{locate_actual_pacing_row(rows, d)}'), 'values': [[value]]}
            for d, value in daily.items()]
    if labels:
        row, col = labels[0]
        data.append({'range': _quoted_range(tab, f'{letter(col + 2)}{row}'), 'values': [[current]]})
        display = str(rows[row - 1][col + 1]).strip() if len(rows[row - 1]) > col + 1 else ''
        needs_number_format = re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})*', display) is None
    else:
        growth_labels = find_label(MTD_FOLLOWERS_LABEL)
        if len(growth_labels) != 1 or growth_labels[0][0] < 2:
            raise ValueError('Expected one MTD Follower Growth label below the first row')
        growth_row, col = growth_labels[0]
        row = growth_row - 1
        if col in (22, 23):
            raise ValueError('Follower summary cannot overlap daily follower column X')
        target = _quoted_range(tab, f'{letter(col + 1)}{row}:{letter(col + 2)}{row}')
        # FORMULA also sees formulas whose displayed value is empty.
        response = sheets.session.get(sheets.base_url + '/values/' + quote(target, safe=''),
                                      params={'valueRenderOption': 'FORMULA'}, timeout=30)
        existing = sheets._json_response(response, 'followers placement check').get('values', [])
        if any(value not in (None, '') for cells in existing for value in cells):
            raise ValueError('Cells above MTD Follower Growth are not empty')
        data.append({'range': target, 'values': [[CURRENT_FOLLOWERS_LABEL, current]]})
        needs_number_format = True
    if needs_number_format:
        response = sheets.session.get(sheets.base_url,
                                      params={'fields': 'sheets(properties(title,sheetId))'}, timeout=30)
        tabs = sheets._json_response(response, 'followers tab lookup').get('sheets', [])
        sheet_id = next(s['properties']['sheetId'] for s in tabs if s['properties']['title'] == tab)
        response = sheets.session.post(sheets.base_url + ':batchUpdate', json={'requests': [{
            'repeatCell': {
                'range': {'sheetId': sheet_id, 'startRowIndex': row - 1, 'endRowIndex': row,
                          'startColumnIndex': col + 1, 'endColumnIndex': col + 2},
                'cell': {'userEnteredFormat': {'numberFormat': {'type': 'NUMBER', 'pattern': '#,##0'}}},
                'fields': 'userEnteredFormat.numberFormat',
            },
        }]}, timeout=30)
        sheets._json_response(response, 'followers number format')
    response = sheets.session.post(sheets.base_url + '/values:batchUpdate',
                                   json={'valueInputOption': 'RAW', 'data': data}, timeout=30)
    sheets._json_response(response, 'followers write')
    for item in data:
        response = sheets.session.get(sheets.base_url + '/values/' + quote(item['range'], safe=''),
                                      params={'valueRenderOption': 'UNFORMATTED_VALUE'}, timeout=30)
        if sheets._json_response(response, 'followers verification').get('values') != item['values']:
            raise RuntimeError('Facebook follower write verification failed')
    return current, sum(daily.values())
