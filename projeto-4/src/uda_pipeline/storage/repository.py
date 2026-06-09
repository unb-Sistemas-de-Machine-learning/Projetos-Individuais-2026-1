from __future__ import annotations

from typing import Iterable

from uda_pipeline.domain.schemas import ExtractedMetric, IngestedDocument, PdfArtifact
from uda_pipeline.storage.sqlite_db import get_connection


def register_document(document: IngestedDocument) -> tuple[int, bool]:
    with get_connection() as connection:
        existing = connection.execute(
            "SELECT id FROM documents WHERE document_hash = ?",
            (document.document_hash,),
        ).fetchone()
        if existing is not None:
            return int(existing["id"]), False

        cursor = connection.execute(
            """
            INSERT INTO documents (company, source_url, document_hash, published_year, published_quarter)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                document.company,
                document.source_url,
                document.document_hash,
                document.published_year,
                document.published_quarter,
            ),
        )
        connection.commit()
        return int(cursor.lastrowid or 0), True


def update_document_artifact(artifact: PdfArtifact) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            UPDATE documents
            SET pdf_path = ?, extracted_text = ?, extraction_status = ?, processed_at = CURRENT_TIMESTAMP
            WHERE document_hash = ?
            """,
            (
                artifact.pdf_path,
                artifact.extracted_text,
                artifact.extraction_status,
                artifact.document_hash,
            ),
        )
        connection.commit()


def get_document_by_hash(document_hash: str) -> dict | None:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT id, company, source_url, document_hash, published_year, published_quarter,
                   pdf_path, extracted_text, extraction_status, processed_at, created_at
            FROM documents
            WHERE document_hash = ?
            """,
            (document_hash,),
        ).fetchone()
    return dict(row) if row is not None else None


def get_document_by_source_url(source_url: str) -> dict | None:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT id, company, source_url, document_hash, published_year, published_quarter,
                   pdf_path, extracted_text, extraction_status, processed_at, created_at
            FROM documents
            WHERE source_url = ?
            """,
            (source_url,),
        ).fetchone()
    return dict(row) if row is not None else None


def log_discovery(
    company: str,
    listing_url: str,
    pdf_url: str,
    status: str,
    message: str | None = None,
    document_hash: str | None = None,
) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO discovery_log (company, listing_url, pdf_url, document_hash, status, message)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (company, listing_url, pdf_url, document_hash, status, message),
        )
        connection.commit()


def save_extracted_metrics(document_hash: str, metrics: Iterable[ExtractedMetric], replace: bool = True) -> int:
    rows = [
        (
            document_hash,
            metric.company,
            metric.year,
            metric.quarter,
            metric.metric_name,
            metric.value,
            metric.unit,
            metric.source_url,
            metric.evidence,
        )
        for metric in metrics
    ]
    if not rows:
        return 0

    with get_connection() as connection:
        if replace:
            connection.execute("DELETE FROM extracted_metrics WHERE document_hash = ?", (document_hash,))
        connection.executemany(
            """
            INSERT INTO extracted_metrics (
                document_hash, company, year, quarter, metric_name, value, unit, source_url, evidence
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.commit()
    return len(rows)


def list_documents() -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, company, source_url, document_hash, published_year, published_quarter,
                   pdf_path, extraction_status, processed_at, created_at
            FROM documents
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def list_discovery_log() -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, company, listing_url, pdf_url, document_hash, status, message, created_at
            FROM discovery_log
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def query_conjuntura(company: str | None = None, year: int | None = None, quarter: int | None = None) -> list[dict]:
    conditions: list[str] = []
    params: list[object] = []

    if company is not None:
        conditions.append("company = ?")
        params.append(company)
    if year is not None:
        conditions.append("year = ?")
        params.append(year)
    if quarter is not None:
        conditions.append("quarter = ?")
        params.append(quarter)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with get_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT company, year, quarter, metric_name, value, unit, source_url, evidence
            FROM extracted_metrics
            {where_clause}
            ORDER BY year DESC, quarter DESC, company ASC, metric_name ASC
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]
