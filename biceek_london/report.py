"""Render the London tracker and private USD report from verified API rows."""
from datetime import timedelta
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
        pairs = [(spend, ratio) for spend, ratio in pairs if spend]
        if not pairs or any(value is None for _, value in pairs):
            return None
        attributed = sum((spend * value for spend, value in pairs), Decimal(0))
        return roas(attributed, sum(spend for spend, _ in pairs))

    separator = "-" * 50
    summary = "\n".join([
        f"🚲 *{TITLE} {day[5:].replace('-', '/')}*",
        f"*Total Spend:* {money(total)} | *ROAS:* {efficiency(weighted_roas([(g, gr), (m, mr)]))}",
        separator,
        f"• *Google Ads Spend:* {money(g)} | {gi:,} impressions | {gc:,} clicks | *ROAS:* {efficiency(gr)}",
        f"• *Meta Ads Spend:* {meta} | *ROAS:* {efficiency(mr)}",
        separator,
        f"*MTD Total Spend:* {money(mtd)} | *ROAS:* {efficiency(weighted_roas(google_mtd + meta_mtd))}",
        separator,
    ])
    link = f"<{sheet_url}|Tracker Sheet Link>"
    return {
        "text": summary + "\n" + link,
        "blocks": [
            {"type": "section", "text": {"type": "mrkdwn", "text": summary}},
            {"type": "section", "text": {"type": "mrkdwn", "text": link}},
        ],
    }
