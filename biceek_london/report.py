"""Render the London tracker and private USD report from verified API rows."""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

TITLE = "Biceek Test - London Daily Report"
HEADERS = [
    "Date", "Google Spend (USD)", "Google Impressions", "Google Clicks",
    "Meta Spend (USD)", "Meta Impressions", "Meta Clicks", "Daily Reported Spend (USD)",
    "MTD Reported Spend (USD)", "Meta Data Status",
]
CENT = Decimal("0.01")


def money(amount):
    return "N/A" if amount is None else f"${amount:,.2f}"


def metrics(spend, impressions, clicks):
    count = (Decimal(str(spend)), int(impressions), int(clicks))
    if any(value < 0 for value in count) or not count[0].is_finite():
        raise ValueError("Invalid delivery metrics")
    return count


def tracker_rows(first, last, google, meta):
    cumulative = Decimal(0)
    month = None
    rows = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        if month != (day.year, day.month):
            month = day.year, day.month
            cumulative = Decimal(0)
        spend, impressions, clicks = google.get(day, (Decimal(0), 0, 0))
        g_spend = spend.quantize(CENT, rounding=ROUND_HALF_UP)
        m = meta.get(day)
        m_spend = m[0].quantize(CENT, rounding=ROUND_HALF_UP) if m else None
        reported = g_spend + (m_spend or Decimal(0))
        cumulative += reported
        rows.append([str(day), g_spend, impressions, clicks, m_spend, m[1] if m else None,
                     m[2] if m else None, reported, cumulative, "Reported" if m else "No API row"])
    return rows


def render(rows, sheet_url):
    day, g, gi, gc, m, mi, mc, total, mtd, _ = rows[-1]
    meta = f"{money(m)} | {mi:,} impressions | {mc:,} clicks" if m is not None else "No API row"
    summary = "\n".join([
        f"🚲 *{TITLE}*",
        day,
        f"*Total Reported Ad Spend:* {money(total)}",
        f"*Google Ads:* {money(g)} | {gi:,} impressions | {gc:,} clicks",
        f"*Meta Ads:* {meta}",
        f"*MTD Reported Ad Spend:* {money(mtd)}",
    ])
    note = "Google uses Pacific dates and Meta uses London dates. — means Meta returned no row."
    table = [["Date", "Google spend / impr. / clicks", "Meta spend / impr. / clicks", "Daily spend", "MTD spend"]]
    for d, gs, gis, gcs, ms, mis, mcs, spent, running, _ in rows:
        if d[:7] != day[:7]:
            continue
        meta_cell = f"{money(ms)} / {mis:,} / {mcs:,}" if ms is not None else "—"
        table.append([d, f"{money(gs)} / {gis:,} / {gcs:,}", meta_cell, money(spent), money(running)])
    return {
        "text": summary + "\n" + note + "\n" + sheet_url,
        "blocks": [
            {"type": "section", "text": {"type": "mrkdwn", "text": summary}},
            {"type": "context", "elements": [{"type": "mrkdwn", "text": note}]},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*Tracker · Month to date* · <{sheet_url}|Open full tracker>"}},
            {"type": "table", "rows": [[{"type": "raw_text", "text": value} for value in row] for row in table]},
        ],
    }


def sheet_values(rows):
    return [HEADERS] + [[float(v) if isinstance(v, Decimal) else "" if v is None else v for v in row] for row in rows]


def validate_sheet(existing, values):
    if not existing:
        return
    if existing[0] != HEADERS:
        raise ValueError("Unexpected London tracker headers")
    for index, row in enumerate(existing[1:], start=1):
        if row and (not row[0] or index >= len(values) or row[0] != values[index][0]):
            raise ValueError("Unexpected dates in London tracker")
