from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

from .database import normalize_question


COLUMN_ALIASES = {
    "question": ("question", "subject", "issue", "ticket_subject", "customer_question"),
    "summary": ("summary", "title", "ticket_summary", "issue_summary"),
    "description": ("description", "body", "details", "ticket_description"),
    "category": ("category", "type", "topic", "product", "product_area"),
    "tags": ("tags", "tag", "labels", "label"),
    "handling_minutes": (
        "handling_minutes", "resolution_minutes", "resolution_time", "handle_time_minutes",
    ),
    "created_at": ("created_at", "created", "opened_at", "start_time"),
    "resolved_at": ("resolved_at", "resolved", "closed_at", "end_time"),
    "satisfaction": ("satisfaction", "csat", "rating", "satisfaction_score"),
    "escalated": ("escalated", "transferred", "is_escalated", "handoff"),
}


def _canonical_name(value: Any) -> str:
    return str(value).strip().lower().replace(" ", "_").replace("-", "_")


def _truthy(value: Any) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value).strip().lower() in {"1", "true", "yes", "y", "escalated", "transferred"}


def read_support_cases(filename: str, content: bytes) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        raw = pd.read_csv(BytesIO(content))
    elif suffix in {".xlsx", ".xlsm"}:
        raw = pd.read_excel(BytesIO(content), engine="openpyxl")
    else:
        raise ValueError("Upload a CSV or Excel (.xlsx) file.")
    if raw.empty:
        raise ValueError("The uploaded file has no support cases.")

    columns = {_canonical_name(column): column for column in raw.columns}
    resolved: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        match = next((columns[alias] for alias in aliases if alias in columns), None)
        if match is not None:
            resolved[canonical] = match
    topic_fields = [
        field for field in ("category", "tags", "summary", "description", "question")
        if field in resolved
    ]
    if not topic_fields:
        raise ValueError(
            "A topic field is required (for example: category, tags, summary, description, or subject)."
        )

    cases = pd.DataFrame(index=raw.index)
    text_field = next(
        (field for field in ("question", "summary", "description") if field in resolved),
        None,
    )
    topic_field = next(
        field for field in ("category", "tags", "summary", "description", "question")
        if field in resolved
    )
    cases["case_text"] = (
        raw[resolved[text_field]].fillna("").astype(str).str.strip()
        if text_field else ""
    )
    cases["topic_label"] = raw[resolved[topic_field]].fillna("").astype(str).str.strip()
    cases = cases[cases["topic_label"] != ""].copy()
    if cases.empty:
        raise ValueError("The topic columns do not contain any usable values.")
    cases["topic"] = cases["topic_label"].map(normalize_question)
    cases["has_text"] = cases["case_text"].str.len() > 0
    cases["normalized_text"] = cases["case_text"].map(normalize_question)
    cases["category"] = (
        raw.loc[cases.index, resolved["category"]].fillna("Unknown").astype(str).str.strip()
        if "category" in resolved
        else raw.loc[cases.index, resolved["tags"]].fillna("Unknown").astype(str).str.strip()
        if "tags" in resolved else "Unknown"
    )

    if "handling_minutes" in resolved:
        cases["handling_minutes"] = pd.to_numeric(
            raw.loc[cases.index, resolved["handling_minutes"]], errors="coerce"
        )
    elif "created_at" in resolved and "resolved_at" in resolved:
        opened = pd.to_datetime(raw.loc[cases.index, resolved["created_at"]], errors="coerce", utc=True)
        closed = pd.to_datetime(raw.loc[cases.index, resolved["resolved_at"]], errors="coerce", utc=True)
        cases["handling_minutes"] = (closed - opened).dt.total_seconds() / 60
    else:
        cases["handling_minutes"] = float("nan")

    cases["satisfaction"] = (
        pd.to_numeric(raw.loc[cases.index, resolved["satisfaction"]], errors="coerce")
        if "satisfaction" in resolved else float("nan")
    )
    cases["escalated"] = (
        raw.loc[cases.index, resolved["escalated"]].map(_truthy)
        if "escalated" in resolved else False
    )
    return cases.reset_index(drop=True)


def analyze_support_cases(cases: pd.DataFrame, documentation_gaps: list[dict[str, object]]) -> dict[str, Any]:
    handling = cases["handling_minutes"].dropna()
    satisfaction = cases["satisfaction"].dropna()
    topic_rows = []
    known_gaps = {str(row["normalized_question"]): row for row in documentation_gaps}
    for topic, group in cases.groupby("topic", sort=False):
        example = group.iloc[0]
        linked = next(
            (
                known_gaps[normalized]
                for normalized in group["normalized_text"]
                if normalized in known_gaps
            ),
            None,
        ) if bool(group["has_text"].any()) else None
        gap_status = (
            "Existing DocuBot gap" if linked
            else "Potential new gap" if bool(group["has_text"].any())
            else "Operational signal only"
        )
        topic_rows.append(
            {
                "topic": topic,
                "topic_label": example["topic_label"],
                "category": example["category"],
                "cases": len(group),
                "avg_handling_minutes": round(group["handling_minutes"].mean(), 1)
                if group["handling_minutes"].notna().any() else None,
                "avg_satisfaction": round(group["satisfaction"].mean(), 2)
                if group["satisfaction"].notna().any() else None,
                "escalation_rate": round(float(group["escalated"].mean()), 4),
                "documentation_gap": gap_status,
                "docubot_gap_events": int(linked["frequency"]) if linked else 0,
            }
        )
    topic_rows.sort(key=lambda row: (-int(row["cases"]), -float(row["escalation_rate"])))
    return {
        "total_cases": len(cases),
        "avg_handling_minutes": round(float(handling.mean()), 1) if not handling.empty else None,
        "avg_satisfaction": round(float(satisfaction.mean()), 2) if not satisfaction.empty else None,
        "escalation_rate": round(float(cases["escalated"].mean()), 4),
        "topics": topic_rows,
        "missing_metrics": [
            label for label, series in (
                ("handling time", handling), ("satisfaction", satisfaction)
            ) if series.empty
        ],
    }
