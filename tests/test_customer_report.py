import unittest

from customer_report import customer_channel, customer_report


class CustomerReportTests(unittest.TestCase):
    def test_channel_link_resolves_and_internal_overlap_is_rejected(self):
        link = "https://example.slack.com/archives/C12345"
        self.assertEqual(customer_channel(link, ("C88888",)), "C12345")
        with self.assertRaises(ValueError):
            customer_channel(link, ("C12345",))

    def test_only_customer_metrics_are_included_and_ordered(self):
        internal = (
            "📊 *Bluevua Daily Report 12/10*\n"
            "*Total Spend:* $8,000 | *Net Revenue:* $24,000 | *ROAS:* 3.00\n"
            "• *RO system Net Revenue:* $4,000\n"
            "• *MTD Paid Media Spend:* $20,000\n"
            "• *MTD Net Revenue:* $60,000\n"
            "• *MTD ROAS:* 3.00\n"
            "• *Avg Daily Budget Remaining:* $1,000\n"
            "• *MTD Follower Growth:* 42\n"
            "• *MTD Spend Pacing:* 90%\n"
            "• *MTD Net Revenue Pacing:* 95%\n"
            "• *Avg Daily Revenue to Hit $1,003,800:* $10,000\n"
            "<https://example.com|Pacing Sheet>"
        )
        self.assertEqual(customer_report(internal).splitlines(), [
            "Daily Report 12/10",
            "Total Spend: $8,000 | Total Revenue: $24,000 | ROAS: 3.00",
            "• MTD Paid Media Spend: $20,000",
            "• MTD Net Revenue: $60,000",
            "• MTD ROAS: 3.00",
            "• MTD Follower Growth: 42",
            "• MTD Spend Pacing: 90%",
            "• MTD Net Revenue Pacing: 95%",
            "• Avg Daily Budget Remaining: $1,000",
            "• Avg Daily Revenue to Hit $1,003,800: $10,000",
        ])
