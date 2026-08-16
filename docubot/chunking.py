from __future__ import annotations

import re

from .models import Chunk, Document


HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def _paragraphs_with_sections(text: str) -> list[tuple[str | None, str]]:
    section: str | None = None
    paragraphs: list[tuple[str | None, str]] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            paragraph = "\n".join(buffer).strip()
            if paragraph:
                paragraphs.append((section, paragraph))
            buffer.clear()

    for line in text.splitlines():
        heading = HEADING_PATTERN.match(line.strip())
        if heading:
            flush()
            section = heading.group(2).strip()
        elif line.strip():
            buffer.append(line.rstrip())
        else:
            flush()
    flush()
    return paragraphs


def _tail_for_overlap(text: str, overlap_tokens: int) -> str:
    if overlap_tokens <= 0:
        return ""
    words = text.split()
    approximate_words = max(1, int(overlap_tokens * 0.75))
    return " ".join(words[-approximate_words:])


def _split_oversized_paragraph(text: str, target_tokens: int) -> list[str]:
    """Force-split a paragraph that cannot fit in a normal chunk."""
    if estimate_tokens(text) <= target_tokens:
        return [text]
    segments: list[str] = []
    current: list[str] = []
    for word in text.split():
        candidate = " ".join([*current, word])
        if current and estimate_tokens(candidate) > target_tokens:
            segments.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        segments.append(" ".join(current))
    return segments or [text]


def chunk_document(
    document: Document,
    *,
    target_tokens: int = 500,
    overlap_tokens: int = 50,
) -> list[Chunk]:
    if target_tokens <= 0 or overlap_tokens < 0 or overlap_tokens >= target_tokens:
        raise ValueError("Require target_tokens > overlap_tokens >= 0")

    chunks: list[Chunk] = []
    for page_number, page_text in enumerate(document.pages, start=1):
        paragraphs = [
            (section, segment)
            for section, paragraph in _paragraphs_with_sections(page_text)
            for segment in _split_oversized_paragraph(paragraph, target_tokens)
        ]
        current_text = ""
        current_section: str | None = None

        def emit(*, preserve_overlap: bool = True) -> None:
            nonlocal current_text
            cleaned = current_text.strip()
            if not cleaned:
                return
            ordinal = len(chunks) + 1
            chunks.append(
                Chunk(
                    chunk_id=f"{document.document_id}-c{ordinal:04d}",
                    document_id=document.document_id,
                    document_name=document.name,
                    text=cleaned,
                    page_number=page_number if document.source_type == "pdf" else None,
                    section=current_section,
                    category=document.category,
                    source_url=document.source_url,
                    content_hash=document.content_hash,
                )
            )
            current_text = _tail_for_overlap(cleaned, overlap_tokens) if preserve_overlap else ""

        for section, paragraph in paragraphs:
            # A citation must never inherit the previous heading merely because
            # overlap text crossed a semantic section boundary. End the old
            # chunk cleanly and start the new section without cross-section overlap.
            if current_text and section != current_section:
                emit(preserve_overlap=False)
                current_section = section
            candidate = f"{current_text}\n\n{paragraph}".strip()
            if current_text and estimate_tokens(candidate) > target_tokens:
                emit()
            if not current_text:
                current_section = section
            current_text = f"{current_text}\n\n{paragraph}".strip()
        emit()
    return chunks
