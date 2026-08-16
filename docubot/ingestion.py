from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path

from .models import Document


def stable_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _document_id(name: str, content_hash: str) -> str:
    safe_name = re.sub(r"[^a-z0-9]+", "-", Path(name).stem.lower()).strip("-")
    return f"{safe_name or 'document'}-{content_hash[:12]}"


def ingest_bytes(
    name: str,
    data: bytes,
    *,
    category: str = "Unknown",
    source_url: str | None = None,
) -> Document:
    suffix = Path(name).suffix.lower()
    content_hash = stable_hash(data)

    if suffix in {".md", ".markdown", ".txt"}:
        pages = (data.decode("utf-8", errors="replace"),)
    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("PDF support requires pypdf. Install requirements.txt.") from exc
        reader = PdfReader(io.BytesIO(data))
        pages = tuple((page.extract_text() or "").strip() for page in reader.pages)
    else:
        raise ValueError(f"Unsupported document type: {suffix or 'no extension'}")

    if not any(page.strip() for page in pages):
        raise ValueError(f"No extractable text found in {name}")

    return Document(
        document_id=_document_id(name, content_hash),
        name=name,
        content_hash=content_hash,
        source_url=source_url or None,
        category=category.strip() or "Unknown",
        pages=pages,
        source_type=suffix.lstrip("."),
    )
