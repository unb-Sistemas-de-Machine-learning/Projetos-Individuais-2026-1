from __future__ import annotations

from hashlib import sha256


def build_document_hash(source_url: str, pdf_bytes: bytes | None = None) -> str:
    hasher = sha256()
    hasher.update(source_url.strip().lower().encode("utf-8"))
    if pdf_bytes:
        hasher.update(pdf_bytes)
    return hasher.hexdigest()
