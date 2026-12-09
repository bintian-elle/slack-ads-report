"""Render the London tracker and private USD report from verified API rows."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

TITLE = "Biceek Test - London Daily Report"
CENT = Decimal("0.01")


def money(amount):
    return "N/A" if amount is None else f"${amount:,.2f}"


def metrics(spend, impressions, clicks):
    count = (Decimal(str(spend)), int(impressions), int(clicks))
    if any(value < 0 for value in count) or not count[0].is_finite():
        raise ValueError("Invalid delivery metrics")
    return count


def roas(value, spend):
    return value / spend if value is not None and spend else None


def tracker_rows(first, last, google, meta, google_values=None, meta_values=None):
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
                     m[2] if m else None, reported, cumulative, "Reported" if m else "No API row",
                     roas((google_values or {}).get(day), spend),
                     roas((meta_values or {}).get(day), m[0]) if m else None])
    return rows


def render(rows, sheet_url):
    day, g, gi, gc, m, mi, mc, total, mtd, _, gr, mr = rows[-1]
    meta = f"{money(m)} | {mi:,} impressions | {mc:,} clicks" if m is not None else "No API row"
    def efficiency(value):
        return "—" if value is None else f"{value:.2f}x"

    month_rows = [row for row in rows if row[0][:7] == day[:7]]
    google_mtd = [(row[1], row[10]) for row in month_rows if row[1]]
    meta_mtd = [(row[4], row[11]) for row in month_rows if row[4]]

    def weighted_roas(pairs):
        if not pairs or any(value is None for _, value in pairs):
            return None
        attributed = sum((spend * value for spend, value in pairs), Decimal(0))
        return roas(attributed, sum(spend for spend, _ in pairs))

    summary = "\n".join([
        f"🚲 *{TITLE}*",
        day,
        f"*Total Reported Ad Spend:* {money(total)}",
        f"*Google Ads:* {money(g)} | {gi:,} impressions | {gc:,} clicks | ROAS {efficiency(gr)}",
        f"*Meta Ads:* {meta} | ROAS {efficiency(mr)}",
        f"*MTD Spend:* {money(mtd)} | *MTD ROAS:* {efficiency(weighted_roas(google_mtd + meta_mtd))}",
        f"*Google MTD ROAS:* {efficiency(weighted_roas(google_mtd))} | "
        f"*Meta MTD ROAS:* {efficiency(weighted_roas(meta_mtd))}",
    ])
    table = [["Date", "Day of week", "Total Spend", "Google Spend", "Google Impressions",
              "Google Clicks", "Google ROAS", "Meta Spend", "Meta Impressions", "Meta Clicks", "Meta ROAS"]]
    for d, gs, gis, gcs, ms, mis, mcs, spent, _, _, groas, mroas in month_rows:
        table.append([d, date.fromisoformat(d).strftime("%A"), money(spent),
                      money(gs), f"{gis:,}", f"{gcs:,}", efficiency(groas),
                      money(ms) if ms is not None else "—", f"{mis:,}" if mis is not None else "—",
                      f"{mcs:,}" if mcs is not None else "—", efficiency(mroas)])
    return {
        "text": summary + "\n" + sheet_url,
        "blocks": [
            {"type": "section", "text": {"type": "mrkdwn", "text": summary}},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*Tracker · Month to date* · <{sheet_url}|Open full tracker>"}},
            {"type": "table", "rows": [[{"type": "raw_text", "text": value} for value in row] for row in table]},
        ],
    }
