import unittest

from docubot.chunking import chunk_document
from docubot.ingestion import ingest_bytes
from docubot.models import Chunk, Document, RetrievedChunk
from docubot.rag import answer_question, evidence_strength, validate_citations


def source(label: str = "S1", score: float = 0.8) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=Chunk(
            chunk_id="permanent-chunk-id",
            document_id="doc-id",
            document_name="guide.md",
            text="Refunds are available for thirty days.",
            page_number=None,
            section="Refunds",
            category="Payments",
            source_url="https://example.com/refunds",
            content_hash="content-hash",
        ),
        score=score,
        citation_label=label,
    )


class IngestionTests(unittest.TestCase):
    def test_markdown_metadata_and_stable_id(self):
        first = ingest_bytes("Guide.md", b"# Setup\n\nInstall the package.", category="Checkout")
        second = ingest_bytes("Guide.md", b"# Setup\n\nInstall the package.", category="Checkout")
        self.assertEqual(first.document_id, second.document_id)
        self.assertEqual(first.category, "Checkout")

    def test_chunking_preserves_section_and_separates_permanent_id(self):
        document = ingest_bytes("Guide.md", b"# Setup\n\nInstall it.\n\n# Usage\n\nRun it.")
        chunks = chunk_document(document, target_tokens=10, overlap_tokens=1)
        self.assertGreaterEqual(len(chunks), 1)
        self.assertEqual(chunks[0].section, "Setup")
        self.assertNotEqual(chunks[0].chunk_id, "S1")

    def test_section_change_does_not_inherit_previous_heading(self):
        body = b"# First\n\nAlpha text.\n\n# Second\n\nBeta text."
        document = ingest_bytes("Guide.md", body)
        chunks = chunk_document(document, target_tokens=50, overlap_tokens=5)
        self.assertEqual([chunk.section for chunk in chunks], ["First", "Second"])
        self.assertNotIn("Alpha text", chunks[1].text)

    def test_oversized_single_paragraph_is_force_split(self):
        document = ingest_bytes("Long.md", ("word " * 100).encode())
        chunks = chunk_document(document, target_tokens=20, overlap_tokens=2)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk.text) < 150 for chunk in chunks))

    def test_markdown_does_not_claim_a_page_number(self):
        document = ingest_bytes("Guide.md", b"# Setup\n\nInstall it.")
        self.assertIsNone(chunk_document(document)[0].page_number)

    def test_single_page_pdf_preserves_page_one_metadata(self):
        document = Document(
            document_id="guide-hash",
            name="Guide.pdf",
            content_hash="hash",
            source_url=None,
            category="Unknown",
            pages=("Single page content.",),
            source_type="pdf",
        )
        self.assertEqual(chunk_document(document)[0].page_number, 1)


class RagPolicyTests(unittest.TestCase):
    def test_evidence_buckets(self):
        self.assertEqual(evidence_strength(0.8), "Strong")
        self.assertEqual(evidence_strength(0.4), "Limited")
        self.assertEqual(evidence_strength(0.1), "Insufficient")

    def test_insufficient_evidence_never_calls_generator(self):
        called = False

        def generator(_: str) -> str:
            nonlocal called
            called = True
            return "Should not happen"

        result = answer_question("Unknown?", [source(score=0.1)], generator)
        self.assertFalse(called)
        self.assertTrue(result.escalated)

    def test_valid_and_invalid_citations(self):
        valid, invalid = validate_citations("Valid [S1], invented [S7].", [source()])
        self.assertEqual(valid, ("S1",))
        self.assertEqual(invalid, ("S7",))

    def test_invalid_citation_downgrades_answer(self):
        result = answer_question("Refund?", [source()], lambda _: "Yes [S7].")
        self.assertEqual(result.evidence_strength, "Insufficient")
        self.assertTrue(result.escalated)

    def test_grounded_answer_passes(self):
        result = answer_question("Refund?", [source()], lambda _: "Refunds last thirty days [S1].")
        self.assertEqual(result.evidence_strength, "Strong")
        self.assertFalse(result.escalated)

    def test_limited_answer_is_cautious_and_warned(self):
        captured = ""

        def generator(prompt: str) -> str:
            nonlocal captured
            captured = prompt
            return "The limited source says thirty days [S1]."

        result = answer_question("Refund?", [source(score=0.4)], generator)
        self.assertIn("Answer cautiously", captured)
        self.assertIsNotNone(result.warning)
        self.assertFalse(result.escalated)

    def test_limited_answer_can_escalate_without_generation(self):
        called = False

        def generator(_: str) -> str:
            nonlocal called
            called = True
            return "Unused [S1]."

        result = answer_question(
            "Refund?", [source(score=0.4)], generator, limited_action="escalate"
        )
        self.assertFalse(called)
        self.assertTrue(result.escalated)


if __name__ == "__main__":
    unittest.main()
