from __future__ import annotations

import html
import re

from .database import normalize_question


def highlight_question_terms(text: str, question: str) -> str:
    """Return HTML-safe evidence text with meaningful exact query terms highlighted."""
    terms = sorted(
        {term for term in normalize_question(question).split() if len(term) >= 3},
        key=len,
        reverse=True,
    )
    escaped = html.escape(text)
    if terms:
        pattern = re.compile(
            rf"(?<!\w)({'|'.join(re.escape(term) for term in terms)})(?!\w)",
            flags=re.IGNORECASE,
        )
        escaped = pattern.sub(r"<mark>\1</mark>", escaped)
    return escaped.replace("\n", "<br>")
