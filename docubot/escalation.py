from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import EscalationRequest, RetrievedChunk


@dataclass(frozen=True)
class EscalationRoute:
    category: str
    team: str
    contact_email: str
    message_template: str


DEFAULT_ROUTES = (
    EscalationRoute("Payments", "Payments Support", "payments-support@example.com", "Please review this Payments question: {question}"),
    EscalationRoute("Refunds", "Payments Support", "payments-support@example.com", "Please review this Refunds question: {question}"),
    EscalationRoute("Checkout", "Checkout Support", "checkout-support@example.com", "Please review this Checkout question: {question}"),
    EscalationRoute("Webhooks", "Developer Support", "developer-support@example.com", "Please review this Webhooks question: {question}"),
    EscalationRoute("Unknown", "General Support", "general-support@example.com", "Please route this documentation question: {question}"),
)


def save_routes(path: Path, routes: list[EscalationRoute]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(route) for route in routes], indent=2), encoding="utf-8")


def load_routes(path: Path) -> list[EscalationRoute]:
    if not path.exists():
        routes = list(DEFAULT_ROUTES)
        save_routes(path, routes)
        return routes
    return [EscalationRoute(**item) for item in json.loads(path.read_text(encoding="utf-8"))]


def build_escalation_request(
    question: str,
    evidence_strength: str,
    sources: list[RetrievedChunk],
    routes: list[EscalationRoute],
) -> EscalationRequest:
    category = sources[0].chunk.category if sources else "Unknown"
    route_map = {route.category: route for route in routes}
    route = route_map.get(category) or route_map.get("Unknown") or DEFAULT_ROUTES[-1]
    try:
        message = route.message_template.format(question=question, category=category)
    except (KeyError, ValueError, IndexError):
        message = f"Please review this {category} documentation question: {question}"
    return EscalationRequest(
        question=question,
        category=category,
        team=route.team,
        contact_email=route.contact_email,
        message=message,
        evidence_strength=evidence_strength,
        top_chunk_id=sources[0].chunk.chunk_id if sources else None,
    )
