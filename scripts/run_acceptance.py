from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

from docubot.chunking import chunk_document
from docubot.generation import OpenAIGenerator
from docubot.ingestion import ingest_bytes
from docubot.rag import answer_question, evidence_strength
from docubot.retrieval import LocalVectorIndex


def load_corpus() -> list:
    corpus_directory = PROJECT_ROOT / "demo_corpus"
    manifest = json.loads((corpus_directory / "manifest.json").read_text(encoding="utf-8"))
    documents = []
    for item in manifest:
        path = corpus_directory / item["filename"]
        documents.append(
            ingest_bytes(
                path.name,
                path.read_bytes(),
                category=item["category"],
                source_url=item["source_url"],
            )
        )
    return documents


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DocuBot's product acceptance set")
    parser.add_argument("--with-generation", action="store_true", help="Call the configured OpenAI model")
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "acceptance" / "results.csv")
    args = parser.parse_args()
    load_dotenv(PROJECT_ROOT / ".env")

    documents = load_corpus()
    chunks = [chunk for document in documents for chunk in chunk_document(document)]
    index = LocalVectorIndex(os.getenv("DOCUBOT_EMBEDDING_MODEL", "all-MiniLM-L6-v2"))
    index.build(chunks)
    questions = json.loads((PROJECT_ROOT / "acceptance" / "questions.json").read_text(encoding="utf-8"))

    generator = None
    if args.with_generation:
        api_key = os.getenv("OPENAI_API_KEY", "")
        if not api_key:
            raise SystemExit("OPENAI_API_KEY is required with --with-generation")
        generator = OpenAIGenerator(api_key, os.getenv("OPENAI_MODEL", "gpt-4o-mini"))

    strong = float(os.getenv("DOCUBOT_STRONG_THRESHOLD", "0.55"))
    limited = float(os.getenv("DOCUBOT_LIMITED_THRESHOLD", "0.35"))
    rows = []
    for item in questions:
        sources = index.search(item["question"], top_k=args.top_k)
        top = sources[0]
        retrieved_expected = any(
            source.chunk.document_name == item["expected_document"]
            and (not item["expected_section"] or source.chunk.section == item["expected_section"])
            for source in sources
        ) if item["answerable"] else None
        strength = evidence_strength(top.score, strong, limited)
        predicted_escalation = strength == "Insufficient"
        answer = ""
        citation_valid = None
        generation_latency_ms = None
        if generator:
            started = time.perf_counter()
            result = answer_question(
                item["question"], sources, generator,
                strong_threshold=strong,
                limited_threshold=limited,
                limited_action=os.getenv("DOCUBOT_LIMITED_ACTION", "cautious"),
            )
            generation_latency_ms = round((time.perf_counter() - started) * 1000)
            predicted_escalation = result.escalated
            answer = result.answer
            citation_valid = not result.invalid_citations and (result.escalated or bool(result.valid_citations))
        rows.append({
            "id": item["id"],
            "type": item["type"],
            "question": item["question"],
            "answerable": item["answerable"],
            "expected_document": item["expected_document"],
            "expected_section": item["expected_section"],
            "top_document": top.chunk.document_name,
            "top_section": top.chunk.section,
            "top_score": round(top.score, 4),
            "retrieved_expected_at_k": retrieved_expected,
            "evidence_strength": strength,
            "predicted_escalation": predicted_escalation,
            "escalation_correct": predicted_escalation == (not item["answerable"]),
            "citation_valid": citation_valid,
            "generation_latency_ms": generation_latency_ms,
            "answer": answer,
        })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    retrieval_hits = sum(row["retrieved_expected_at_k"] is True for row in rows)
    answerable_count = sum(item["answerable"] for item in questions)
    escalation_hits = sum(row["escalation_correct"] for row in rows)
    print(f"Corpus: {len(documents)} documents, {len(chunks)} chunks")
    print(f"Expected source retrieved@{args.top_k}: {retrieval_hits}/{answerable_count}")
    print(f"Escalation decisions at configured thresholds: {escalation_hits}/{len(rows)}")
    print(f"Results: {args.output}")


if __name__ == "__main__":
    main()
