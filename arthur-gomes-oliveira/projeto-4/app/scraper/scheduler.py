import os
import logging
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler
from app.scraper.poller import varrer_todas_fontes

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

INTERVALO_HORAS = int(os.getenv("POLLING_INTERVAL_HOURS", "24"))


def main():
    scheduler = BlockingScheduler()
    scheduler.add_job(varrer_todas_fontes, "interval", hours=INTERVALO_HORAS)
    logger.info("Scheduler iniciado. Intervalo: %dh. Executando varredura inicial...", INTERVALO_HORAS)
    varrer_todas_fontes()
    scheduler.start()


if __name__ == "__main__":
    main()
