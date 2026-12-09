#!/usr/bin/env python3
"""Update the London tracker, then post to the Biceek Slack channel."""
import argparse
from copy import copy
from datetime import date, datetime, timedelta
from decimal import Decimal
import fcntl
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote
from zoneinfo import ZoneInfo

from report import render, metrics, tracker_rows
from tracker import tracker_updates

ROOT = Path(__file__).resolve().parent
DAILY_ROOT = Path("/home/ubuntu/services/biceek-daily-report")
GOOGLE_ID = "3899167048"
META_ID = "1517039893602881"
SHEET_ID = "1jzNRyBTimFRRKi2bf2BNrx4I2Dfmb3N3XpKn1IiRjsI"
SHEET_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid=0"
GOOGLE_START = date(2026, 12, 1)  # Shared tracker baseline. Google does not expose the date of creation.
PACIFIC = ZoneInfo("America/Los_Angeles")
LONDON = ZoneInfo("Europe/London")
EASTERN = ZoneInfo("America/New_York")


def add(left, right):
    return tuple(a + b for a, b in zip(left, right))


def reconcile_meta_period(rows, first, end, total):
    zero = (Decimal(0), 0, 0)
    daily_total = zero
    days = [first + timedelta(days=offset) for offset in range((end - first).days)]
    for day in days:
        daily_total = add(daily_total, rows.get(day, zero))
    if daily_total != total:
        raise ValueError("London Meta daily rows do not match account totals")
    for day in days:
        rows.setdefault(day, zero)


def google_rows(last):
    from packages.cli import google
    from packages.core.runtime import Budget, lock
    from packages.google_ads import queries
    from packages.google_common.client import Client

    home = google.home()
    config = google.settings(home)
    original, connection, path = google.resolve(home, "google-ads", "google-ads.biceek")
    account = dict(original, external_id=GOOGLE_ID, account_ref="google-ads.biceek-london")
    fields = ["customer.id", "metrics.cost_micros", "metrics.impressions", "metrics.clicks"]
    budget = Budget(100, 15)
    client = Client("google-ads", account, connection, path, home, budget, 2)

    def read(period, daily=False):
        result = queries.run(client, "reports.query", {
            "resource": "customer", "period": period, "max_rows": 366 if daily else 1,
            "fields": fields + (["segments.date"] if daily else []),
        }, config["query"])
        if not result["coverage"]["complete"]:
            raise ValueError("Incomplete London Google report")
        return result["data"]

    def parse(row):
        m = row["metrics"]
        if row["customer"]["id"] != GOOGLE_ID:
            raise ValueError("Unexpected London Google customer")
        return metrics(Decimal(m["costMicros"]) / 1_000_000, m["impressions"], m["clicks"])

    rows, purchases = {}, {}
    with lock(home / "state/query.lock", budget):
        first = GOOGLE_START
        while first <= last:
            end = min(first + timedelta(days=31), last + timedelta(days=1))
            period = {"start": str(first), "end": str(end)}
            days = read(period, daily=True)
            total = read(period)
            daily_total = (Decimal(0), 0, 0)
            for row in days:
                day = date.fromisoformat(row["segments"]["date"])
                if not first <= day < end or day in rows:
                    raise ValueError("Unexpected or duplicate London Google date")
                rows[day] = parse(row)
                daily_total = add(daily_total, rows[day])
            if len(total) != 1 or daily_total != parse(total[0]):
                raise ValueError("London Google daily rows do not match account totals")
            if daily_total[0]:
                attributed = queries.run(client, "reports.query", {
                    "resource": "campaign", "period": period, "max_rows": config["query"]["max_rows"],
                    "fields": ["segments.date", "campaign.id", "segments.conversion_action_category",
                               "metrics.conversions_value"],
                    "filters": [{"field": "segments.conversion_action_category", "op": "=", "value": "PURCHASE"}],
                }, config["query"])
                if not attributed["coverage"]["complete"]:
                    raise ValueError("Incomplete London Google purchase attribution")
                for offset in range((end-first).days):
                    purchases[first+timedelta(days=offset)] = Decimal(0)
                for row in attributed["data"]:
                    day = date.fromisoformat(row["segments"]["date"])
                    if not first <= day < end or row["segments"]["conversionActionCategory"] != "PURCHASE":
                        raise ValueError("Unexpected London purchase attribution row")
                    purchases[day] += Decimal(str(row["metrics"]["conversionsValue"]))
            first = end
        identity = client.identity
        if identity["currencyCode"] != "USD" or identity["timeZone"] != PACIFIC.key:
            raise ValueError("Unexpected London Google currency or timezone")
    return rows, purchases


def meta_rows(last):
    from packages.cli import meta_ads
    from packages.core.runtime import Budget, lock
    from packages.meta_ads import queries, reports
    from packages.meta_ads.client import ACCOUNT_FIELDS, Client

    home = meta_ads.home()
    config = meta_ads.settings(home)
    account, connection, path = meta_ads.resolve(home, "meta-ads.biceek")
    budget = Budget(100, 15)
    registered = Client(account, connection, path, home, budget, 2)
    with lock(home / "state/query.lock", budget):
        registered.verify()
        client = copy(registered)
        client.account = dict(account, external_id=META_ID, account_ref="meta-ads.biceek-london")
        client.identity = None
        client.verify()
        identity = client.get("act_" + META_ID, {"fields": ACCOUNT_FIELDS + ",created_time"})
        if identity["account_id"] != META_ID or identity["currency"] != "USD" or identity["timezone_name"] != LONDON.key:
            raise ValueError("Unexpected London Meta account, currency or timezone")
        first = datetime.fromisoformat(identity["created_time"]).astimezone(LONDON).date()
        rows, purchases = {}, {}
        start = first
        while start <= last:
            end = min(start + timedelta(days=30), last + timedelta(days=1))
            def read(daily):
                fields = ["spend", "impressions", "clicks", "date_start", "date_stop"]
                data = queries.run(client, "insights.query", {
                    "period": {"start": str(start), "end": str(end)}, "level": "account",
                    "fields": fields + (["action_values"] if daily else []),
                    "time_increment": 1 if daily else "all_days", "max_rows": 31 if daily else 1,
                }, config["query"])
                fetched = list(reports.fetched_rows(data))
                if (not data["coverage"]["complete"] or data.get("partial_error")
                        or len(fetched) != data["count"] or any(row["account_id"] != META_ID for row in fetched)):
                    raise ValueError("Incomplete or unexpected London Meta report")
                return fetched

            for row in read(daily=True):
                day = date.fromisoformat(row["date_start"])
                if row["date_stop"] != str(day) or not start <= day < end or day in rows:
                    raise ValueError("Unexpected or duplicate London Meta date")
                rows[day] = metrics(row["spend"], row["impressions"], row["clicks"])
                values = [Decimal(a["value"]) for a in row.get("action_values", [])
                          if a["action_type"] == "offsite_conversion.fb_pixel_purchase"]
                if len(values) > 1:
                    raise ValueError("Duplicate Meta website-purchase attribution")
                purchases[day] = values[0] if values else Decimal(0)
            totals = read(daily=False)
            if totals:
                row = totals[0]
                if row["date_start"] != str(start) or row["date_stop"] != str(end - timedelta(days=1)):
                    raise ValueError("Unexpected dates in London Meta totals")
                total = metrics(row["spend"], row["impressions"], row["clicks"])
            else:
                # A successful, empty unsegmented Insights response has no reported activity.
                total = (Decimal(0), 0, 0)
            reconcile_meta_period(rows, start, end, total)
            start = end
    return first, rows, purchases


def update_sheet(config, rows):
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.service_account import Credentials

    credentials = Credentials.from_service_account_file(
        config["sheets_credentials"], scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    session = AuthorizedSession(credentials)
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}"
    address = base + "/values/" + quote("Sheet1!A1:K", safe="")
    res = session.get(address, params={"valueRenderOption": "FORMULA"}, timeout=30)
    if res.status_code != 200:
        raise RuntimeError(f"London Sheets read failed: HTTP {res.status_code}")
    changes, checks = tracker_updates(res.json().get("values", []), rows)
    if not changes:
        return
    res = session.post(base + ":batchUpdate", json={"requests": changes}, timeout=40)
    if res.status_code != 200:
        raise RuntimeError(f"London Sheets write failed: HTTP {res.status_code}")
    res = session.get(address, params={"valueRenderOption": "FORMULA"}, timeout=30)
    if res.status_code != 200:
        raise RuntimeError("London Sheets verification failed")
    grid = res.json()["values"]
    for (row, col), expected in checks.items():
        actual = grid[row-1][col] if col < len(grid[row-1]) else ""
        if actual != ("" if expected is None else expected):
            raise RuntimeError(f"London Sheets verification failed at row {row}, column {col+1}")


def require_formal_sent(day, state_dir):
    try:
        state = json.loads((state_dir / f"{day}.json").read_text())
    except FileNotFoundError:
        state = {}
    if state.get("status") != "sent" or not state.get("ts"):
        raise RuntimeError(f"Waiting for the formal Biceek report for {day}")


def deliver(config, day, payload, state_dir):
    from daily import BOT_USER, CHANNEL, Slack, SlackFailure, atomic, read_json

    state_path = state_dir / f"{day}.json"
    state = read_json(state_path, {})
    if state.get("status") == "sent":
        return state["ts"]
    if state:
        raise RuntimeError("Uncertain London delivery requires reconciliation")
    slack = Slack(config["slack_bot_token"])
    if slack.call("auth.test", {}).get("user_id") != BOT_USER:
        raise ValueError("Unexpected London report Slack bot")
    atomic(state_path, {"status": "sending"})
    try:
        response = slack.call("chat.postMessage", {"channel": CHANNEL, **payload,
                                                   "unfurl_links": False, "unfurl_media": False})
    except SlackFailure as error:
        if not error.ambiguous:
            state_path.unlink()
        raise
    if response["channel"] != CHANNEL:
        raise RuntimeError("Unexpected Slack destination")
    atomic(state_path, {"status": "sent", "ts": response["ts"], "channel": response["channel"]})
    return response["ts"]


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="Read APIs and render without changing Sheets or Slack")
    mode.add_argument("--tracker-only", action="store_true", help="Update the tracker without sending Slack")
    args = parser.parse_args()
    day = args.date or datetime.now(EASTERN).date() - timedelta(days=1)
    if day >= min(datetime.now(PACIFIC).date(), datetime.now(LONDON).date()) or day < GOOGLE_START:
        raise ValueError("London report requires a closed day on both platforms")
    state_dir = ROOT / "state"
    state_dir.mkdir(exist_ok=True)
    with (state_dir / "run.lock").open("a") as run_lock:
        fcntl.flock(run_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not (args.preview or args.tracker_only):
            require_formal_sent(day, DAILY_ROOT / "state")
        google, google_values = google_rows(day)
        start, meta, meta_values = meta_rows(day)
        if start != GOOGLE_START:
            raise ValueError("London Meta creation date differs from tracker baseline")
        rows = tracker_rows(start, day, google, meta, google_values, meta_values)
        payload = render(rows, SHEET_URL)
        if args.preview:
            print(json.dumps(payload, ensure_ascii=False))
            return
        sys.path.append(str(DAILY_ROOT))
        from daily import load_config

        config = load_config()
        update_sheet(config, rows)
        result = {"date": str(day), "rows": len(rows)}
        if not args.tracker_only:
            result["slack_ts"] = deliver(config, day, payload, state_dir)
        print(json.dumps(result))


if __name__ == "__main__":
    main()
