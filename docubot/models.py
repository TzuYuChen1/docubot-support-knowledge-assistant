from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Document:
    document_id: str
    name: str
    content_hash: str
    source_url: str | None
    category: str
    pages: tuple[str, ...]
    source_type: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    document_name: str
    text: str
    page_number: int | None
    section: str | None
    category: str
    source_url: str | None
    content_hash: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Chunk":
        return cls(**value)


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: Chunk
    score: float
    citation_label: str


@dataclass(frozen=True)
class AnswerResult:
    answer: str
    evidence_strength: str
    sources: tuple[RetrievedChunk, ...]
    valid_citations: tuple[str, ...]
    invalid_citations: tuple[str, ...]
    escalated: bool
    warning: str | None = None


@dataclass(frozen=True)
class EscalationRequest:
    question: str
    category: str
    team: str
    contact_email: str
    message: str
    evidence_strength: str
    top_chunk_id: str | None
