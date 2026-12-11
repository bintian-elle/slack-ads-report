"""Customer-facing Slack report: explicitly allow only summary metrics."""

import re
from urllib.parse import urlsplit


def customer_channel(value, internal_channels):
    value = value.strip()
    if not value:
        return None
    if not re.fullmatch(r"[CG][A-Z0-9]+", value):
        url = urlsplit(value)
        host = url.hostname or ""
        if host == "app.slack.com":
            pattern = r"/client/T[A-Z0-9]+/([CG][A-Z0-9]+)/?"
        elif host.endswith(".slack.com"):
            pattern = r"/(?:archives|messages)/([CG][A-Z0-9]+)(?:/p\d+)?/?"
        else:
            pattern = ""
        match = re.fullmatch(pattern, url.path) if url.scheme == "https" else None
        if not match:
            raise ValueError("Invalid SLACK_SCHEDULED_CHANNEL_CUSTOMER")
        value = match[1]
    if value in internal_channels or value == "C088GB3TJPM":
        raise ValueError("Customer Slack channel must differ from internal channels")
    return value


def customer_report(internal_report):
    lines = internal_report.replace("*", "").splitlines()
    title = re.search(r"Daily Report \d{2}/\d{2}$", lines[0])
    daily = re.fullmatch(r"Total Spend: ([^|]+) \| Net Revenue: ([^|]+) \| ROAS: (.+)", lines[1])
    if not title or not daily:
        raise ValueError("Customer daily totals were not available")
    output = [
        title[0],
        f"Total Spend: {daily[1]} | Total Revenue: {daily[2]} | ROAS: {daily[3]}",
    ]
    for label in (
        "MTD Paid Media Spend", "MTD Net Revenue", "MTD ROAS",
        "MTD Follower Growth", "MTD Spend Pacing", "MTD Net Revenue Pacing",
        "Avg Daily Budget Remaining", "Avg Daily Revenue to Hit",
    ):
        prefix = f"• {label}"
        candidates = [line for line in lines if line.startswith(
            (prefix + ":", prefix + " $") if label == "Avg Daily Revenue to Hit" else prefix + ":"
        )]
        if len(candidates) != 1:
            raise ValueError(f"Customer report metric was not available: {label}")
        output.append(candidates[0])
    return "\n".join(output)
