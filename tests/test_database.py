import tempfile
import unittest
from pathlib import Path

from docubot.analytics import estimate_roi, usage_metrics
from docubot.database import InteractionStore, normalize_question


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.store = InteractionStore(Path(self.temporary_directory.name) / "docubot.db")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def log(self, question="How can I request a refund?", escalated=False):
        return self.store.log(
            question=question,
            evidence_strength="Insufficient" if escalated else "Strong",
            escalated=escalated,
            retrieved_document="payments.md",
            top_chunk_id="payments-c0001",
            top_score=0.7,
            response_latency_ms=125,
            answer="Example answer",
        )

    def test_log_and_feedback_round_trip(self):
        interaction_id = self.log()
        self.store.record_feedback(interaction_id, False, "Citation did not answer it")
        item = self.store.list_interactions()[0]
        self.assertFalse(item.helpful)
        self.assertEqual(item.feedback_comment, "Citation did not answer it")

    def test_gap_groups_include_escalations_and_not_helpful(self):
        self.log("How can I request a refund?", escalated=True)
        interaction_id = self.log("Can I request refund?")
        self.store.record_feedback(interaction_id, False)
        groups = self.store.gap_groups()
        self.assertGreaterEqual(len(groups), 1)
        self.assertEqual(sum(int(group["frequency"]) for group in groups), 2)

    def test_normalization_is_transparent(self):
        self.assertEqual(normalize_question("How can I request a refund?"), "request refund")

    def test_usage_metrics(self):
        first = self.log()
        self.log(escalated=True)
        self.store.record_feedback(first, True)
        metrics = usage_metrics(self.store.list_interactions())
        self.assertEqual(metrics["total"], 2)
        self.assertEqual(metrics["answer_rate"], 0.5)
        self.assertEqual(metrics["helpful_rate"], 1.0)

    def test_roi_formula(self):
        result = estimate_roi(1000, 300, 10, 3, 25, 299)
        self.assertEqual(result["lookup_cases"], 300)
        self.assertEqual(result["minutes_saved_per_case"], 7)
        self.assertEqual(result["hours_saved"], 35)
        self.assertEqual(result["gross_savings"], 875)
        self.assertEqual(result["net_savings"], 576)

    def test_mock_ticket_creation_is_idempotent(self):
        interaction_id = self.log(escalated=True)
        values = {
            "interaction_id": interaction_id,
            "question": "How can I request a refund?",
            "category": "Payments",
            "team": "Payments Support",
            "contact_email": "payments@example.com",
            "message": "Please review this question.",
            "evidence_strength": "Insufficient",
            "top_chunk_id": "payments-c0001",
        }
        first = self.store.create_ticket(**values)
        second = self.store.create_ticket(**values)
        self.assertEqual(first.ticket_id, "DOC-000001")
        self.assertEqual(first, second)
        self.assertEqual(first.status, "Open")
        self.assertEqual(first.team, "Payments Support")
        self.assertEqual(len(self.store.list_tickets()), 1)
        self.assertEqual(
            self.store.get_ticket_for_interaction(interaction_id).ticket_id,
            first.ticket_id,
        )

    def test_ticket_requires_known_interaction(self):
        with self.assertRaises(KeyError):
            self.store.create_ticket(
                interaction_id=999,
                question="Unknown",
                category="Unknown",
                team="General Support",
                contact_email="support@example.com",
                message="Review",
                evidence_strength="Insufficient",
                top_chunk_id=None,
            )


if __name__ == "__main__":
    unittest.main()
