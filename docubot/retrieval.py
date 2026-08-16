from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .models import Chunk, RetrievedChunk


class LocalVectorIndex:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self.chunks: list[Chunk] = []
        self.embeddings = np.empty((0, 0), dtype=np.float32)
        self._model = None
        self._faiss_index = None

    def _load_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise RuntimeError("Install sentence-transformers from requirements.txt.") from exc
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def _encode(self, texts: list[str]) -> np.ndarray:
        vectors = self._load_model().encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    def build(self, chunks: list[Chunk]) -> None:
        if not chunks:
            raise ValueError("Cannot build an index without chunks")
        self.chunks = list(chunks)
        self.embeddings = self._encode([chunk.text for chunk in chunks])
        self._build_faiss()

    def upsert_documents(self, new_chunks: list[Chunk]) -> None:
        """Add new documents and replace older content with the same filename."""
        if not new_chunks:
            return
        incoming_names = {chunk.document_name for chunk in new_chunks}
        incoming_hashes = {chunk.content_hash for chunk in new_chunks}
        retained = [
            chunk
            for chunk in self.chunks
            if chunk.document_name not in incoming_names and chunk.content_hash not in incoming_hashes
        ]
        self.build(retained + new_chunks)

    def delete_document(self, document_id: str) -> None:
        retained = [chunk for chunk in self.chunks if chunk.document_id != document_id]
        if len(retained) == len(self.chunks):
            raise KeyError(f"Unknown document: {document_id}")
        if not retained:
            self.chunks = []
            self.embeddings = np.empty((0, 0), dtype=np.float32)
            self._faiss_index = None
            return
        self.build(retained)

    def _build_faiss(self) -> None:
        try:
            import faiss
        except ImportError as exc:
            raise RuntimeError("Install faiss-cpu from requirements.txt.") from exc
        index = faiss.IndexFlatIP(self.embeddings.shape[1])
        index.add(self.embeddings)
        self._faiss_index = index

    def search(self, query: str, top_k: int = 4) -> list[RetrievedChunk]:
        if self._faiss_index is None or not self.chunks:
            raise RuntimeError("Build or load the index before searching")
        query_vector = self._encode([query])
        limit = min(max(1, top_k), len(self.chunks))
        scores, positions = self._faiss_index.search(query_vector, limit)
        return [
            RetrievedChunk(
                chunk=self.chunks[int(position)],
                score=float(score),
                citation_label=f"S{rank}",
            )
            for rank, (score, position) in enumerate(zip(scores[0], positions[0]), start=1)
            if position >= 0
        ]

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        np.save(directory / "embeddings.npy", self.embeddings)
        payload = {
            "model_name": self.model_name,
            "chunks": [chunk.to_dict() for chunk in self.chunks],
        }
        (directory / "metadata.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> "LocalVectorIndex":
        payload = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        instance = cls(payload["model_name"])
        instance.chunks = [Chunk.from_dict(value) for value in payload["chunks"]]
        instance.embeddings = np.load(directory / "embeddings.npy").astype(np.float32)
        instance._build_faiss()
        return instance
