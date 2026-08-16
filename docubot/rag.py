from __future__ import annotations

import re
from collections.abc import Callable

from .models import AnswerResult, RetrievedChunk


CITATION_PATTERN = re.compile(r"\[S(\d+)\]")


def evidence_strength(score: float, strong: float = 0.55, limited: float = 0.35) -> str:
    if strong <= limited:
        raise ValueError("Strong threshold must be greater than limited threshold")
    if score >= strong:
        return "Strong"
    if score >= limited:
        return "Limited"
    return "Insufficient"


def validate_citations(answer: str, sources: list[RetrievedChunk]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    allowed = {source.citation_label for source in sources}
    cited = {f"S{number}" for number in CITATION_PATTERN.findall(answer)}
    return tuple(sorted(cited & allowed)), tuple(sorted(cited - allowed))


def build_prompt(question: str, sources: list[RetrievedChunk]) -> str:
    context_blocks = []
    for source in sources:
        chunk = source.chunk
        location = chunk.document_name
        if chunk.section:
            location += f" — {chunk.section}"
        if chunk.page_number:
            location += f", page {chunk.page_number}"
        context_blocks.append(f"[{source.citation_label}] {location}\n{chunk.text}")
    context = "\n\n".join(context_blocks)
    return f"""You are DocuBot, a documentation support assistant.
Use only the supplied sources. Cite every factual claim with one or more of the exact source labels provided.
Do not strengthen, generalize, or add implications beyond what a source explicitly states, even when they seem conventional.
Never invent a source label. If the context is inadequate, say that the documentation does not provide enough evidence.

SOURCES
{context}

QUESTION
{question}
"""


def answer_question(
    question: str,
    sources: list[RetrievedChunk],
    generator: Callable[[str], str],
    *,
    strong_threshold: float = 0.55,
    limited_threshold: float = 0.35,
    limited_action: str = "cautious",
) -> AnswerResult:
    top_score = sources[0].score if sources else -1.0
    strength = evidence_strength(top_score, strong_threshold, limited_threshold)
    if strength == "Insufficient":
        return AnswerResult(
            answer="The available documentation does not provide enough evidence to answer this question.",
            evidence_strength=strength,
            sources=tuple(sources),
            valid_citations=(),
            invalid_citations=(),
            escalated=True,
        )

    if strength == "Limited" and limited_action == "escalate":
        return AnswerResult(
            answer="The available documentation provides only limited evidence, so this question should be reviewed by support.",
            evidence_strength=strength,
            sources=tuple(sources),
            valid_citations=(),
            invalid_citations=(),
            escalated=True,
            warning="Limited evidence: no automated factual answer was generated.",
        )
    if strength == "Limited" and limited_action != "cautious":
        raise ValueError("limited_action must be 'cautious' or 'escalate'")

    prompt = build_prompt(question, sources)
    warning = None
    if strength == "Limited":
        prompt += "\n\nEVIDENCE POLICY\nThe retrieval evidence is limited. Answer cautiously, explicitly state the limitation, and do not infer beyond the cited text."
        warning = "Limited evidence: verify the cited passages or contact support before relying on this answer."
    answer = generator(prompt)
    valid, invalid = validate_citations(answer, sources)
    if invalid or not valid:
        return AnswerResult(
            answer="The generated response could not be verified against the retrieved documentation.",
            evidence_strength="Insufficient",
            sources=tuple(sources),
            valid_citations=valid,
            invalid_citations=invalid,
            escalated=True,
            warning="Citation validation failed; the response was not shown.",
        )
    return AnswerResult(
        answer=answer,
        evidence_strength=strength,
        sources=tuple(sources),
        valid_citations=valid,
        invalid_citations=invalid,
        escalated=False,
        warning=warning,
    )
