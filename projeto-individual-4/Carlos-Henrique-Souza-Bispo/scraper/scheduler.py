from __future__ import annotations

import logging
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)


def create_scheduler(pipeline_function: Callable[[dict], None]) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="America/Sao_Paulo")

    def scrape_and_process() -> None:
        from catalog.catalog_db import is_hash_known
        from scraper.ri_scraper import scrape_all_companies

        logger.info("Scheduler: iniciando varredura dos portais RI")
        new_pdfs = scrape_all_companies()
        processed_count = 0
        skipped_count = 0

        for pdf_data in new_pdfs:
            if is_hash_known(pdf_data["hash"]):
                logger.info("Ignorando PDF ja processado: %s", pdf_data["url"])
                skipped_count += 1
                continue
            try:
                pipeline_function(pdf_data)
                processed_count += 1
            except Exception:
                logger.exception("Erro ao processar %s", pdf_data["url"])

        logger.info("Ciclo completo. Novos: %s | duplicados: %s", processed_count, skipped_count)

    scheduler.add_job(
        scrape_and_process,
        trigger=CronTrigger(hour=8, minute=0),
        id="daily_scrape",
        name="Varredura diaria dos portais RI",
        replace_existing=True,
    )
    return scheduler

