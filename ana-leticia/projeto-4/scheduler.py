"""
scheduler.py — Gatilho de Ingestão Automática (Polling / CronJob)
Usa APScheduler para varrer as páginas de RI diariamente.
Implementa idempotência via hash SHA-256 antes de qualquer chamada ao LLM.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from crawler import crawl_all_sources, download_pdf, DiscoveredPDF, RI_SOURCES
from database import (
    init_db,
    is_already_processed,
    register_document,
    save_operational_data,
    sha256_of_bytes,
    log_run_start,
    log_run_finish,
)
from extractor import extract_from_pdf, ChunkingStrategy

logger = logging.getLogger(__name__)


# ── Pipeline de ingestão de um único documento ────────────────────────────────

def ingest_document(pdf_info: DiscoveredPDF) -> bool:
    """
    Processa um PDF descoberto pelo crawler.
    Retorna True se foi processado com sucesso, False se ignorado/falhou.
    """
    logger.info("Processando: %s — %s %s", pdf_info.empresa, pdf_info.trimestre, pdf_info.url)

    # 1. Download do PDF
    pdf_bytes = download_pdf(pdf_info.url)
    if pdf_bytes is None:
        logger.error("Falha no download: %s", pdf_info.url)
        return False

    # 2. IDEMPOTÊNCIA: verificar hash antes de chamar o LLM (evita custo desnecessário)
    file_hash = sha256_of_bytes(pdf_bytes)
    if is_already_processed(file_hash):
        logger.info("Já processado (hash=%s…): %s", file_hash[:12], pdf_info.url)
        return False

    # 3. Extração com LLM
    # Escolha automática de estratégia: chunking semântico por padrão
    dados = extract_from_pdf(
        pdf_bytes=pdf_bytes,
        empresa=pdf_info.empresa,
        ano=pdf_info.ano,
        trimestre=pdf_info.trimestre,
        strategy=ChunkingStrategy.SEMANTIC_CHUNKING,
    )
    if dados is None:
        logger.error("Extração falhou para: %s %s", pdf_info.empresa, pdf_info.trimestre)
        return False

    # 4. Registrar no catálogo (linhagem)
    doc_id = register_document(
        url=pdf_info.url,
        file_hash=file_hash,
        empresa=pdf_info.empresa,
        ano=pdf_info.ano,
        trimestre=pdf_info.trimestre,
        tipo=pdf_info.tipo,
    )

    # 5. Persistir dados com linhagem
    save_operational_data(
        document_id=doc_id,
        data=dados.model_dump(),
        source_pdf_url=pdf_info.url,
    )

    logger.info("✓ Dados salvos: %s %s (doc_id=%d)", pdf_info.empresa, pdf_info.trimestre, doc_id)
    return True


# ── Tarefa principal do scheduler ─────────────────────────────────────────────

def run_pipeline():
    """Executa o ciclo completo de coleta e processamento."""
    run_id = log_run_start()
    logger.info("=== Pipeline iniciado [run_id=%d] ===", run_id)

    docs_found = docs_new = docs_failed = 0

    try:
        # 1. Crawl de todas as fontes de RI
        discovered = crawl_all_sources(RI_SOURCES, delay=2.0)
        docs_found = len(discovered)
        logger.info("Total de PDFs descobertos: %d", docs_found)

        # 2. Ingestão documento por documento
        for pdf_info in discovered:
            success = ingest_document(pdf_info)
            if success:
                docs_new += 1
            elif success is False:
                # False aqui pode ser "já processado" (não é falha)
                pass

    except Exception as e:
        logger.exception("Erro fatal no pipeline: %s", e)
        log_run_finish(run_id, docs_found, docs_new, docs_failed, "error")
        return

    log_run_finish(run_id, docs_found, docs_new, docs_failed, "ok")
    logger.info(
        "=== Pipeline concluído [run_id=%d] | encontrados=%d novos=%d falhos=%d ===",
        run_id, docs_found, docs_new, docs_failed,
    )


# ── Configuração do Scheduler ─────────────────────────────────────────────────

def build_scheduler() -> BackgroundScheduler:
    """
    Cria e configura o APScheduler.
    Padrão: executa uma vez por dia às 07:00 UTC.
    Pode ser sobrescrito via variável de ambiente PIPELINE_CRON.
    """
    cron_expr = os.getenv("PIPELINE_CRON", "0 7 * * *")  # minuto hora dia mês diasemana
    parts = cron_expr.split()

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_pipeline,
        trigger=CronTrigger(
            minute=parts[0],
            hour=parts[1],
            day=parts[2],
            month=parts[3],
            day_of_week=parts[4],
        ),
        id="uda_pipeline",
        name="UDA Pipeline — Coleta de Prévias RI",
        replace_existing=True,
        max_instances=1,  # Evita execuções simultâneas
    )
    return scheduler


def start_scheduler() -> BackgroundScheduler:
    """Inicia o scheduler e retorna a instância para controle externo."""
    init_db()
    scheduler = build_scheduler()
    scheduler.start()
    logger.info("Scheduler iniciado. Próxima execução: %s", scheduler.get_jobs()[0].next_run_time)
    return scheduler
