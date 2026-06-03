"""
main.py — Ponto de Entrada do Pipeline UDA
==========================================
Inicializa o scheduler de coleta e a API FastAPI em conjunto.

Uso:
    python main.py

Variáveis de ambiente necessárias (veja .env.example):
    OPENAI_API_KEY, OPENAI_MODEL, POLL_INTERVAL_HOURS, DATABASE_PATH, API_PORT
"""

import os
import sys

import uvicorn
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

# Configuração de logging
logger.remove()
logger.add(sys.stderr, level="INFO", format="{time:HH:mm:ss} | {level} | {message}")
logger.add("data/pipeline.log", rotation="10 MB", level="DEBUG")


def main():
    from src.catalog import DataCatalog
    from src.extractor import PDFExtractor
    from src.collector import CollectorPipeline, ScheduledCollector
    from src.api import app

    # Inicializa componentes
    db_path = os.getenv("DATABASE_PATH", "data/pipeline.db")
    catalog = DataCatalog(db_path=db_path)
    extractor = PDFExtractor()
    pipeline = CollectorPipeline(catalog=catalog, extractor=extractor)

    # Inicia scheduler de coleta em background
    interval_h = int(os.getenv("POLL_INTERVAL_HOURS", "24"))
    scheduler = ScheduledCollector(pipeline=pipeline, interval_hours=interval_h)
    scheduler.iniciar()

    # Inicia API
    port = int(os.getenv("API_PORT", "8000"))
    logger.info(f"API disponível em http://localhost:{port}/docs")

    try:
        uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")
    finally:
        scheduler.parar()


if __name__ == "__main__":
    main()
