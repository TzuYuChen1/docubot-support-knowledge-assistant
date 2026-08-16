import unittest

from docubot.support_analytics import analyze_support_cases, read_support_cases


class SupportAnalyticsTests(unittest.TestCase):
    def test_csv_aliases_and_summary(self):
        content = (
            "subject,product,resolution_time,csat,transferred\n"
            "How can I request a refund?,Payments,30,5,yes\n"
            "Can I request refund?,Payments,10,3,no\n"
            "Where is my invoice?,Billing,20,4,no\n"
        ).encode()
        cases = read_support_cases("tickets.csv", content)
        result = analyze_support_cases(
            cases,
            [{"normalized_question": "request refund", "frequency": 2}],
        )
        self.assertEqual(result["total_cases"], 3)
        self.assertEqual(result["avg_handling_minutes"], 20.0)
        self.assertEqual(result["avg_satisfaction"], 4.0)
        self.assertAlmostEqual(result["escalation_rate"], 1 / 3, places=4)
        self.assertEqual(result["topics"][0]["cases"], 2)
        self.assertEqual(result["topics"][0]["documentation_gap"], "Existing DocuBot gap")

    def test_accepts_operational_export_without_question_text(self):
        cases = read_support_cases(
            "tickets.csv",
            b"ticket_id,category,handling_minutes,csat,escalated\n1,Refund,25,4,yes\n",
        )
        result = analyze_support_cases(cases, [])
        self.assertEqual(result["topics"][0]["topic_label"], "Refund")
        self.assertEqual(result["topics"][0]["documentation_gap"], "Operational signal only")

    def test_requires_a_topic_field(self):
        with self.assertRaisesRegex(ValueError, "topic field"):
            read_support_cases("tickets.csv", b"ticket_id,csat\n1,5\n")

    def test_calculates_minutes_from_timestamps(self):
        content = (
            "issue,opened_at,closed_at\n"
            "Cannot pay,2026-01-01T10:00:00Z,2026-01-01T10:45:00Z\n"
        ).encode()
        cases = read_support_cases("tickets.csv", content)
        self.assertEqual(cases.iloc[0]["handling_minutes"], 45)


if __name__ == "__main__":
    unittest.main()
