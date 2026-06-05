"""
Pipeline: orchestrates the full ETL for a single document.

Flow:
  1. Compute SHA-256 of URL → check DB → skip if known
  2. Download PDF
  3. Parse PDF → extract pages
  4. Chunk pages
  5. Extract metrics via LLM
  6. Persist Document + OperationalMetric + Lineage
"""
import logging

from app.database.models import Document, OperationalMetric
from app.database.session import get_session
from app.ingestion.downloader import download_pdf
from app.ingestion.scraper import scrape_all
from app.lineage.lineage import record_lineage
from app.processing.chunker import chunk_pages
from app.processing.extractor import extract_metrics
from app.processing.pdf_parser import parse_pdf
from app.utils.hashing import hash_url

logger = logging.getLogger(__name__)


def _document_exists(session, sha256: str) -> bool:
    return (
        session.query(Document).filter(Document.sha256 == sha256).first()
        is not None
    )


def process_candidate(company: str, url: str) -> None:
    """Full pipeline for a single PDF candidate."""
    sha = hash_url(url)
    session = get_session()

    try:
        if _document_exists(session, sha):
            logger.info("[%s] Already processed, skipping: %s", company, url)
            return

        # 1. Download
        local_path = download_pdf(url)
        if local_path is None:
            logger.warning("[%s] Download failed: %s", company, url)
            return

        # 2. Persist document record early (before extraction)
        doc = Document(
            company=company,
            source_url=url,
            sha256=sha,
            local_path=str(local_path),
        )
        session.add(doc)
        session.flush()  # get doc.id without committing

        # 3. Parse PDF
        pages = parse_pdf(local_path)
        if not pages:
            logger.warning("[%s] No pages extracted from %s", company, url)
            session.rollback()
            return

        # 4. Chunk
        chunks = chunk_pages(pages)

        # 5. Extract via LLM
        metrics = extract_metrics(chunks, company, url)
        if metrics is None:
            logger.warning("[%s] Extraction returned None for %s", company, url)
            session.rollback()
            return

        # 6. Persist metrics
        orm_metric = OperationalMetric(
            document_id=doc.id,
            company=metrics.company,
            year=metrics.year,
            quarter=metrics.quarter,
            launches_vgv=metrics.launches_vgv,
            net_sales_vgv=metrics.net_sales_vgv,
            inventory_vgv=metrics.inventory_vgv,
            vso=metrics.vso,
            launched_units=metrics.launched_units,
            sold_units=metrics.sold_units,
        )
        session.add(orm_metric)

        # 7. Record lineage
        record_lineage(
            session=session,
            document_id=doc.id,
            source_url=metrics.source_url,
            source_page=metrics.source_page,
        )

        session.commit()
        logger.info(
            "[%s] Committed — %s Q%s/%s",
            company,
            metrics.company,
            metrics.quarter,
            metrics.year,
        )

    except Exception as exc:
        session.rollback()
        logger.error("[%s] Pipeline error for %s: %s", company, url, exc)
    finally:
        session.close()


def run_pipeline() -> None:
    """Scrape all portals and process new documents."""
    logger.info("=== Pipeline run started ===")
    candidates = scrape_all()
    logger.info("Found %d candidates across all companies.", len(candidates))

    for candidate in candidates:
        process_candidate(candidate["company"], candidate["url"])

    logger.info("=== Pipeline run complete ===")
