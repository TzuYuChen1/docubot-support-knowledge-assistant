import tempfile
import unittest
from pathlib import Path

from docubot.escalation import EscalationRoute, build_escalation_request, load_routes, save_routes
from tests.test_core import source


class EscalationTests(unittest.TestCase):
    def test_routes_round_trip_and_build_structured_request(self):
        routes = [EscalationRoute("Payments", "Billing", "billing@example.com", "Review: {question}")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "routes.json"
            save_routes(path, routes)
            loaded = load_routes(path)
        request = build_escalation_request("Can I refund?", "Insufficient", [source()], loaded)
        self.assertEqual(request.team, "Billing")
        self.assertEqual(request.contact_email, "billing@example.com")
        self.assertIn("Can I refund?", request.message)

    def test_invalid_message_template_falls_back_safely(self):
        routes = [EscalationRoute("Payments", "Billing", "billing@example.com", "Broken {missing}")]
        request = build_escalation_request("Can I refund?", "Insufficient", [source()], routes)
        self.assertIn("Can I refund?", request.message)
        self.assertIn("Payments", request.message)


if __name__ == "__main__":
    unittest.main()
