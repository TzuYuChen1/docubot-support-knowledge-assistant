import unittest

import numpy as np

from docubot.models import Chunk
from docubot.retrieval import LocalVectorIndex


def chunk(document_id: str, name: str, content_hash: str, text: str) -> Chunk:
    return Chunk(
        chunk_id=f"{document_id}-c0001",
        document_id=document_id,
        document_name=name,
        text=text,
        page_number=None,
        section="Test",
        category="Unknown",
        source_url=None,
        content_hash=content_hash,
    )


class FakeIndex(LocalVectorIndex):
    def _encode(self, texts: list[str]) -> np.ndarray:
        values = []
        for text in texts:
            length = float(max(1, len(text)))
            vector = np.array([length, 1.0], dtype=np.float32)
            values.append(vector / np.linalg.norm(vector))
        return np.stack(values)


class CorpusLifecycleTests(unittest.TestCase):
    def test_upsert_adds_new_document_without_losing_existing_one(self):
        index = FakeIndex()
        first = chunk("one-a", "one.md", "hash-a", "first")
        second = chunk("two-a", "two.md", "hash-b", "second")
        index.build([first])
        index.upsert_documents([second])
        self.assertEqual({item.document_name for item in index.chunks}, {"one.md", "two.md"})

    def test_upsert_replaces_same_filename_and_delete_is_targeted(self):
        index = FakeIndex()
        old = chunk("one-old", "one.md", "hash-old", "old")
        other = chunk("two", "two.md", "hash-two", "other")
        replacement = chunk("one-new", "one.md", "hash-new", "new")
        index.build([old, other])
        index.upsert_documents([replacement])
        self.assertEqual({item.document_id for item in index.chunks}, {"one-new", "two"})
        index.delete_document("one-new")
        self.assertEqual([item.document_id for item in index.chunks], ["two"])


if __name__ == "__main__":
    unittest.main()
