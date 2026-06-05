"""
Application entry point.

Responsibilities:
  1. Initialise the database schema.
  2. Schedule the pipeline with APScheduler (daily).
  3. Run an immediate pipeline pass on startup.
  4. Serve the FastAPI app via uvicorn.
"""
import logging
import threading

import uvicorn
from apscheduler.schedulers.background import BackgroundScheduler

from app.api.main import app
from app.config import SCHEDULE_HOUR
from app.database.session import init_db
from app.pipeline import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


def _start_scheduler() -> None:
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        run_pipeline,
        trigger="cron",
        hour=SCHEDULE_HOUR,
        minute=0,
        id="daily_pipeline",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler started — pipeline runs daily at %sh UTC.", SCHEDULE_HOUR)


def _run_initial_pipeline() -> None:
    """Run the pipeline once at startup in a background thread."""
    def _run():
        try:
            run_pipeline()
        except Exception as exc:
            logger.error("Initial pipeline run failed: %s", exc)

    t = threading.Thread(target=_run, daemon=True, name="initial-pipeline")
    t.start()


if __name__ == "__main__":
    logger.info("Initialising database schema…")
    init_db()

    logger.info("Starting background scheduler…")
    _start_scheduler()

    logger.info("Running initial pipeline pass…")
    _run_initial_pipeline()

    logger.info("Starting API server on :8000")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
