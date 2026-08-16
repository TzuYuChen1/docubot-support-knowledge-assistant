from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


STOP_WORDS = {
    "a", "an", "and", "are", "can", "do", "does", "for", "how", "i", "in",
    "is", "it", "my", "of", "on", "or", "the", "to", "what", "when", "where",
    "with", "you", "your",
}


@dataclass(frozen=True)
class Interaction:
    id: int
    question: str
    normalized_question: str
    created_at: str
    evidence_strength: str
    status: str
    retrieved_document: str | None
    top_chunk_id: str | None
    top_score: float | None
    response_latency_ms: int
    answer: str
    helpful: bool | None
    feedback_comment: str | None


@dataclass(frozen=True)
class SupportTicket:
    id: int
    ticket_id: str
    interaction_id: int
    created_at: str
    status: str
    question: str
    category: str
    team: str
    contact_email: str
    message: str
    evidence_strength: str
    top_chunk_id: str | None


def normalize_question(question: str) -> str:
    words = re.findall(r"[a-z0-9]+", question.lower())
    meaningful = [word for word in words if word not in STOP_WORDS]
    return " ".join(meaningful) or " ".join(words)


class InteractionStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    question TEXT NOT NULL,
                    normalized_question TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    evidence_strength TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('answered', 'escalated')),
                    retrieved_document TEXT,
                    top_chunk_id TEXT,
                    top_score REAL,
                    response_latency_ms INTEGER NOT NULL,
                    answer TEXT NOT NULL,
                    helpful INTEGER,
                    feedback_comment TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS support_tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    interaction_id INTEGER NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('Open', 'In progress', 'Resolved')),
                    question TEXT NOT NULL,
                    category TEXT NOT NULL,
                    team TEXT NOT NULL,
                    contact_email TEXT NOT NULL,
                    message TEXT NOT NULL,
                    evidence_strength TEXT NOT NULL,
                    top_chunk_id TEXT,
                    FOREIGN KEY(interaction_id) REFERENCES interactions(id)
                )
                """
            )

    def log(
        self,
        *,
        question: str,
        evidence_strength: str,
        escalated: bool,
        retrieved_document: str | None,
        top_chunk_id: str | None,
        top_score: float | None,
        response_latency_ms: int,
        answer: str,
    ) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO interactions (
                    question, normalized_question, created_at, evidence_strength,
                    status, retrieved_document, top_chunk_id, top_score,
                    response_latency_ms, answer
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    question,
                    normalize_question(question),
                    datetime.now(UTC).isoformat(),
                    evidence_strength,
                    "escalated" if escalated else "answered",
                    retrieved_document,
                    top_chunk_id,
                    top_score,
                    max(0, int(response_latency_ms)),
                    answer,
                ),
            )
            return int(cursor.lastrowid)

    def record_feedback(self, interaction_id: int, helpful: bool, comment: str = "") -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE interactions SET helpful = ?, feedback_comment = ? WHERE id = ?",
                (int(helpful), comment.strip() or None, interaction_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(f"Unknown interaction: {interaction_id}")

    def list_interactions(self, limit: int = 500) -> list[Interaction]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM interactions ORDER BY id DESC LIMIT ?", (max(1, limit),)
            ).fetchall()
        return [self._from_row(row) for row in rows]

    def create_ticket(
        self,
        *,
        interaction_id: int,
        question: str,
        category: str,
        team: str,
        contact_email: str,
        message: str,
        evidence_strength: str,
        top_chunk_id: str | None,
    ) -> SupportTicket:
        """Create one local support ticket per interaction, or return the existing ticket."""
        with self._connect() as connection:
            interaction = connection.execute(
                "SELECT id FROM interactions WHERE id = ?", (interaction_id,)
            ).fetchone()
            if interaction is None:
                raise KeyError(f"Unknown interaction: {interaction_id}")
            connection.execute(
                """
                INSERT OR IGNORE INTO support_tickets (
                    interaction_id, created_at, status, question, category, team,
                    contact_email, message, evidence_strength, top_chunk_id
                ) VALUES (?, ?, 'Open', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    interaction_id,
                    datetime.now(UTC).isoformat(),
                    question,
                    category,
                    team,
                    contact_email,
                    message,
                    evidence_strength,
                    top_chunk_id,
                ),
            )
            row = connection.execute(
                "SELECT * FROM support_tickets WHERE interaction_id = ?", (interaction_id,)
            ).fetchone()
        return self._ticket_from_row(row)

    def get_ticket_for_interaction(self, interaction_id: int) -> SupportTicket | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM support_tickets WHERE interaction_id = ?", (interaction_id,)
            ).fetchone()
        return None if row is None else self._ticket_from_row(row)

    def list_tickets(self, limit: int = 500) -> list[SupportTicket]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM support_tickets ORDER BY id DESC LIMIT ?", (max(1, limit),)
            ).fetchall()
        return [self._ticket_from_row(row) for row in rows]

    def gap_groups(self, limit: int = 20) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    normalized_question,
                    COUNT(*) AS frequency,
                    SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalations,
                    SUM(CASE WHEN helpful = 0 THEN 1 ELSE 0 END) AS not_helpful,
                    MAX(created_at) AS latest,
                    MIN(question) AS example_question
                FROM interactions
                WHERE status = 'escalated' OR helpful = 0
                GROUP BY normalized_question
                ORDER BY frequency DESC, latest DESC
                LIMIT ?
                """,
                (max(1, limit),),
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Interaction:
        value = dict(row)
        value["helpful"] = None if value["helpful"] is None else bool(value["helpful"])
        return Interaction(**value)

    @staticmethod
    def _ticket_from_row(row: sqlite3.Row) -> SupportTicket:
        value = dict(row)
        value["ticket_id"] = f"DOC-{value['id']:06d}"
        return SupportTicket(**value)
