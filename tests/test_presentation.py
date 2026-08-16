import unittest

from docubot.presentation import highlight_question_terms


class PresentationTests(unittest.TestCase):
    def test_highlights_meaningful_question_terms(self):
        rendered = highlight_question_terms(
            "A refund can fail when the bank rejects it.",
            "What happens if a refund fails?",
        )
        self.assertIn("<mark>refund</mark>", rendered)
        self.assertNotIn("<mark>the</mark>", rendered)

    def test_escapes_document_html_before_highlighting(self):
        rendered = highlight_question_terms("Use <script> for refund", "How does refund work?")
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("<script>", rendered)


if __name__ == "__main__":
    unittest.main()
