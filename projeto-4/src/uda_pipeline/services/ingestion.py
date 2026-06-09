from __future__ import annotations

from uda_pipeline.domain.schemas import DocumentIngestionRequest, IngestedDocument
from uda_pipeline.services.fingerprint import build_document_hash
from uda_pipeline.storage.repository import register_document


def ingest_document(document: DocumentIngestionRequest) -> dict:
    document_hash = build_document_hash(document.source_url)
    stored_document = IngestedDocument(
        company=document.company,
        source_url=document.source_url,
        document_hash=document_hash,
        published_year=document.published_year,
        published_quarter=document.published_quarter,
    )
    document_id, created = register_document(stored_document)
    return {
        "id": document_id,
        "created": created,
        "document_hash": document_hash,
    }
