from __future__ import annotations

from fastapi import APIRouter, Query

from uda_pipeline.domain.schemas import DocumentIngestionRequest
from uda_pipeline.services.collector_job import run_ri_collection_cycle
from uda_pipeline.services.ingestion import ingest_document
from uda_pipeline.storage.repository import list_documents, list_discovery_log, query_conjuntura
from uda_pipeline.services.extraction import extract_from_document
from uda_pipeline.storage.repository import get_document_by_hash
from uda_pipeline.services.heuristic_extractor import heuristic_extract
from uda_pipeline.settings import settings

router = APIRouter()


@router.get("/health")
def health_check() -> dict:
    return {"status": "ok"}


@router.get("/api/documents")
def get_documents() -> list[dict]:
    return list_documents()


@router.get("/api/sources")
def get_sources() -> list[dict]:
    return [{"company": source.company, "listing_url": source.listing_url} for source in settings.ri_sources]


@router.get("/api/conjuntura")
def get_conjuntura(
    empresa: str | None = Query(default=None),
    ano: int | None = Query(default=None, ge=2000),
    trimestre: int | None = Query(default=None, ge=1, le=4),
) -> list[dict]:
    return query_conjuntura(company=empresa, year=ano, quarter=trimestre)


@router.post("/api/documents")
def post_document(document: DocumentIngestionRequest) -> dict:
    return ingest_document(document)


@router.post("/api/collector/run")
def run_collector() -> dict:
    return run_ri_collection_cycle()


@router.get("/api/collector/logs")
def collector_logs() -> list[dict]:
    return list_discovery_log()


@router.post("/api/documents/{document_hash}/extract")
def extract_document(document_hash: str) -> dict:
    result = extract_from_document(document_hash)
    return result


@router.get("/api/documents/{document_hash}")
def get_document(document_hash: str) -> dict:
    doc = get_document_by_hash(document_hash)
    if not doc:
        return {"error": "not_found"}
    return doc


@router.post("/api/documents/{document_hash}/extract/heuristic")
def extract_document_heuristic(document_hash: str) -> dict:
    return heuristic_extract(document_hash)
