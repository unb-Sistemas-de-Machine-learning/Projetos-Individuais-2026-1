"""Ponto de entrada: inicializa BD, agenda pipeline diário e sobe a API."""
import logging
import threading

import uvicorn
from apscheduler.schedulers.background import BackgroundScheduler

from app.api.main import app
from app.config import SCHEDULE_HOUR
from app.database.session import init_db
from app.pipeline import executar_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


def _iniciar_scheduler() -> None:
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        executar_pipeline, trigger="cron",
        hour=SCHEDULE_HOUR, minute=0,
        id="pipeline_diario", replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler iniciado — pipeline executa diariamente às %sh UTC.", SCHEDULE_HOUR)


def _executar_pipeline_inicial() -> None:
    def _run():
        try:
            executar_pipeline()
        except Exception as exc:
            logger.error("Falha na execução inicial: %s", exc)
    threading.Thread(target=_run, daemon=True, name="pipeline-inicial").start()


if __name__ == "__main__":
    init_db()
    _iniciar_scheduler()
    _executar_pipeline_inicial()
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
