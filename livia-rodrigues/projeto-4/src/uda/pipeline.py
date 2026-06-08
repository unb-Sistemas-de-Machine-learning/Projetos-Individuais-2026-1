"""Orquestrador ponta-a-ponta: ingestão -> extração -> catálogo.

Une as três camadas. É o que o gatilho (cron/polling) chama a cada ciclo.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from . import extractor
from .catalog import Catalog
from .config import SETTINGS
from .ingestion import DiscoveredDoc, discover_new_documents


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class DocResult:
    empresa: str | None
    source_url: str
    doc_hash: str
    status: str            # processed | failed | skipped
    n_records: int = 0
    strategy: str | None = None
    detail: str | None = None


def process_document(catalog: Catalog, doc: DiscoveredDoc) -> DocResult:
    """Processa um único documento inédito e persiste com linhagem."""
    catalog.register_document(
        doc_hash=doc.doc_hash,
        source_url=doc.source_url,
        empresa=doc.empresa,
        local_path=doc.local_path,
        discovered_at=_now(),
    )
    try:
        outcome = extractor.extract_from_pdf(doc.content, empresa_hint=doc.empresa)
    except Exception as exc:  # falha de extração não trava o lote
        catalog.mark_failed(doc.doc_hash, f"extract error: {exc}", _now())
        return DocResult(doc.empresa, doc.source_url, doc.doc_hash, "failed", detail=str(exc))

    n = catalog.save_records(
        doc_hash=doc.doc_hash,
        records=outcome.registros,
        processed_at=_now(),
        llm_mode=outcome.llm_mode,
    )
    return DocResult(
        empresa=doc.empresa,
        source_url=doc.source_url,
        doc_hash=doc.doc_hash,
        status="processed",
        n_records=n,
        strategy=outcome.strategy,
    )


def run_once(*, include_web: bool = True, include_local: bool = True) -> list[DocResult]:
    """Um ciclo do gatilho: descobre PDFs inéditos e processa cada um."""
    SETTINGS.ensure_dirs()
    results: list[DocResult] = []
    with Catalog() as catalog:
        docs = discover_new_documents(
            catalog, include_web=include_web, include_local=include_local
        )
        if not docs:
            print("[pipeline] nenhum documento novo encontrado.")
        for doc in docs:
            res = process_document(catalog, doc)
            print(
                f"[pipeline] {res.status:9s} {res.empresa or '-':18s} "
                f"{res.n_records} registro(s)  <- {res.source_url}"
            )
            results.append(res)
    return results


def watch(interval_seconds: int | None = None, *, include_web: bool = True) -> None:
    """Polling contínuo das fontes (modo 'watch')."""
    from .ingestion import load_sources

    interval = interval_seconds or load_sources().defaults.get("poll_interval_seconds", 86400)
    print(f"[pipeline] modo watch — varrendo a cada {interval}s. Ctrl+C para sair.")
    while True:
        run_once(include_web=include_web, include_local=True)
        time.sleep(interval)


def summarize(results: list[DocResult]) -> dict:
    """Resumo agregável (útil para logs e evidências)."""
    return {
        "documentos": len(results),
        "processados": sum(1 for r in results if r.status == "processed"),
        "falhas": sum(1 for r in results if r.status == "failed"),
        "registros": sum(r.n_records for r in results),
        "detalhes": [asdict(r) for r in results],
    }
