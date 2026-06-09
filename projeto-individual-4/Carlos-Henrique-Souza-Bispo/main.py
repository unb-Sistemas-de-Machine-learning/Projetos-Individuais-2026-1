from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(DATA_DIR / "pipeline.log", encoding="utf-8"),
        ],
    )


logger = logging.getLogger(__name__)


def infer_period(text: str, default_year: int | None = None, default_quarter: int | None = None) -> tuple[int, int]:
    normalized = text.lower()
    match = re.search(r"([1-4])\s*t\s*([0-9]{2}|20[0-9]{2})", normalized)
    if match:
        quarter = int(match.group(1))
        year_raw = int(match.group(2))
        return (2000 + year_raw if year_raw < 100 else year_raw), quarter

    match = re.search(r"(20[0-9]{2}).{0,12}?([1-4])\s*t", normalized)
    if match:
        return int(match.group(1)), int(match.group(2))

    now = datetime.now()
    return default_year or now.year, default_quarter or ((now.month - 1) // 3 + 1)


def run_pipeline(pdf_data: dict) -> None:
    """Orquestra download/cache, parsing, LLM, validacao, banco e linhagem."""
    from catalog.catalog_db import (
        mark_pdf_processing_failed,
        mark_pdf_processing_success,
        register_pdf_detected,
        save_or_update_dados,
    )
    from processing.chunker import create_chunks
    from processing.llm_extractor import LLM_MODEL, PROMPT_VERSION, extract_from_document
    from processing.pdf_reader import extract_pages
    from processing.validator import to_db_dict, validate_llm_output
    from scraper.ri_scraper import save_pdf_locally

    pdf_hash = pdf_data["hash"]
    pdf_url = pdf_data["url"]
    company_name = pdf_data["company"]
    pdf_bytes = pdf_data.get("bytes")

    catalog_id = register_pdf_detected(pdf_hash, pdf_url, company_name)

    try:
        if not pdf_bytes:
            raise ValueError("pdf_data precisa conter os bytes do PDF em 'bytes'")

        pdf_path = save_pdf_locally(pdf_bytes, company_name, pdf_hash)
        expected_year, expected_quarter = infer_period(f"{pdf_url} {pdf_path.name}")

        pages = extract_pages(pdf_path)
        chunks = create_chunks(pages)
        raw_data = extract_from_document(chunks, company_name, expected_year, expected_quarter)
        if not raw_data:
            raise ValueError("LLM nao retornou dados extraidos")

        dados_validados = validate_llm_output(raw_data, pdf_url=pdf_url, pdf_hash=pdf_hash)
        if not dados_validados:
            raise ValueError("Dados nao passaram no contrato semantico")

        paginas = sorted({page for chunk in chunks for page in chunk.source_pages})
        save_or_update_dados(
            dados_dict=to_db_dict(dados_validados),
            pdf_catalog_id=catalog_id,
            paginas_extraidas=paginas,
            modelo_llm=LLM_MODEL,
            prompt_versao=PROMPT_VERSION,
        )
        mark_pdf_processing_success(pdf_hash)
        logger.info("Pipeline completo: %s %s...", company_name, pdf_hash[:8])
    except Exception as exc:
        logger.exception("Pipeline falhou: %s - %s", company_name, exc)
        mark_pdf_processing_failed(pdf_hash, str(exc))
        raise


if __name__ == "__main__":
    setup_logging()

    from api.app import app
    from catalog.catalog_db import init_db
    from scraper.scheduler import create_scheduler

    init_db()
    scheduler = create_scheduler(run_pipeline)
    scheduler.start()
    logger.info("Scheduler iniciado - varredura diaria as 08:00 America/Sao_Paulo")

    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")

