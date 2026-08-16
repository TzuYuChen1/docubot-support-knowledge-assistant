from __future__ import annotations

from .database import Interaction


def usage_metrics(interactions: list[Interaction]) -> dict[str, float | int]:
    total = len(interactions)
    answered = sum(item.status == "answered" for item in interactions)
    escalated = total - answered
    ratings = [item.helpful for item in interactions if item.helpful is not None]
    helpful = sum(value is True for value in ratings)
    median_latency = 0.0
    if interactions:
        values = sorted(item.response_latency_ms for item in interactions)
        middle = len(values) // 2
        median_latency = float(values[middle]) if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
    return {
        "total": total,
        "answered": answered,
        "escalated": escalated,
        "answer_rate": answered / total if total else 0.0,
        "rated": len(ratings),
        "helpful_rate": helpful / len(ratings) if ratings else 0.0,
        "median_latency_ms": median_latency,
    }


def estimate_roi(
    monthly_tickets: int,
    monthly_lookup_tickets: int,
    minutes_before: float,
    minutes_after: float,
    hourly_agent_cost: float,
    monthly_price: float,
) -> dict[str, float]:
    if any(value < 0 for value in (
        monthly_tickets, monthly_lookup_tickets, minutes_before, minutes_after,
        hourly_agent_cost, monthly_price
    )):
        raise ValueError("ROI inputs cannot be negative")
    if monthly_lookup_tickets > monthly_tickets:
        raise ValueError("Lookup tickets cannot exceed total monthly tickets")
    lookup_cases = float(monthly_lookup_tickets)
    minutes_saved_per_case = max(0.0, minutes_before - minutes_after)
    hours_saved = lookup_cases * minutes_saved_per_case / 60
    gross_savings = hours_saved * hourly_agent_cost
    net_savings = gross_savings - monthly_price
    roi_percent = (net_savings / monthly_price * 100) if monthly_price else 0.0
    return {
        "lookup_cases": lookup_cases,
        "minutes_saved_per_case": minutes_saved_per_case,
        "hours_saved": hours_saved,
        "gross_savings": gross_savings,
        "net_savings": net_savings,
        "roi_percent": roi_percent,
    }
