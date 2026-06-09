from __future__ import annotations

import os

from uda_pipeline.collectors.ri import build_discovered_pdfs, discover_pdf_urls, fetch_listing_page
from uda_pipeline.domain.schemas import IngestedDocument
from uda_pipeline.services.extraction import extract_from_document
from uda_pipeline.services.fingerprint import build_document_hash
from uda_pipeline.services.pdf_processing import process_pdf
from uda_pipeline.storage.repository import (
    get_document_by_hash,
    get_document_by_source_url,
    log_discovery,
    register_document,
    update_document_artifact,
)
from uda_pipeline.settings import Settings, settings


def run_ri_collection_cycle(config: Settings = settings) -> dict:
    discovered_count = 0
    processed_count = 0
    skipped_count = 0
    errors: list[str] = []

    for source in config.ri_sources:
        try:
            html = fetch_listing_page(source.listing_url)
            listing = discover_pdf_urls(source.company, source.listing_url, html)
            discovered = build_discovered_pdfs(source.company, source.listing_url, listing.pdf_links)
            discovered.sort(
                key=lambda item: (
                    item.published_year or 0,
                    item.published_quarter or 0,
                    item.pdf_url,
                ),
                reverse=True,
            )
            discovered = discovered[: config.max_pdfs_per_source]
            discovered_count += len(discovered)

            for item in discovered:
                try:
                    url_hash = build_document_hash(item.pdf_url)
                    if get_document_by_source_url(item.pdf_url) is not None or get_document_by_hash(url_hash) is not None:
                        skipped_count += 1
                        log_discovery(item.company, item.listing_url, item.pdf_url, "skipped", "duplicate source URL", url_hash)
                        continue

                    artifact = process_pdf(item.company, item.pdf_url, config.raw_pdf_dir)
                    existing = get_document_by_hash(artifact.document_hash)
                    if existing is not None:
                        skipped_count += 1
                        log_discovery(item.company, item.listing_url, item.pdf_url, "skipped", "duplicate document hash", artifact.document_hash)
                        continue

                    register_document(
                        IngestedDocument(
                            company=item.company,
                            source_url=item.source_url,
                            document_hash=artifact.document_hash,
                            published_year=item.published_year,
                            published_quarter=item.published_quarter,
                        )
                    )
                    update_document_artifact(artifact)
                    if os.getenv("OPENAI_API_KEY"):
                        try:
                            extraction_result = extract_from_document(artifact.document_hash)
                            log_discovery(
                                item.company,
                                item.listing_url,
                                item.pdf_url,
                                "extracted",
                                f"downloaded, parsed and extracted {extraction_result.get('saved_metrics', 0)} metrics",
                                artifact.document_hash,
                            )
                        except Exception as extraction_error:  # noqa: BLE001
                            log_discovery(
                                item.company,
                                item.listing_url,
                                item.pdf_url,
                                "llm_error",
                                str(extraction_error),
                                artifact.document_hash,
                            )
                    else:
                        log_discovery(
                            item.company,
                            item.listing_url,
                            item.pdf_url,
                            "processed",
                            "downloaded and parsed; OPENAI_API_KEY not set, semantic extraction pending",
                            artifact.document_hash,
                        )
                    processed_count += 1
                except Exception as item_error:  # noqa: BLE001
                    skipped_count += 1
                    log_discovery(item.company, item.listing_url, item.pdf_url, "error", str(item_error))
        except Exception as source_error:  # noqa: BLE001
            errors.append(f"{source.company}: {source_error}")

    return {
        "discovered": discovered_count,
        "processed": processed_count,
        "skipped": skipped_count,
        "errors": errors,
    }
