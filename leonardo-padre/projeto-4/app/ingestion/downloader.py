"""Baixa PDFs a partir de URLs e os salva em storage/pdfs/."""
import logging
from pathlib import Path

import requests

from app.config import REQUEST_HEADERS, REQUEST_TIMEOUT, STORAGE_PATH
from app.utils.hashing import hash_url

logger = logging.getLogger(__name__)


def download_pdf(url: str) -> tuple[Path, bytes] | tuple[None, None]:
    """
    Baixa o PDF de *url* para STORAGE_PATH.
    Nome do arquivo = SHA-256 da URL (determinístico).
    Retorna (path, bytes) em sucesso ou (None, None) em falha.
    """
    dest: Path = STORAGE_PATH / (hash_url(url) + ".pdf")

    if dest.exists():
        logger.debug("PDF já em disco: %s", dest)
        return dest, dest.read_bytes()

    try:
        resp = requests.get(url, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT, stream=True)
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "")
        if "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
            logger.warning("URL não parece ser um PDF (%s): %s", content_type, url)
            return None, None

        data = b"".join(resp.iter_content(chunk_size=8192))
        dest.write_bytes(data)
        logger.info("PDF salvo → %s", dest)
        return dest, data

    except requests.RequestException as exc:
        logger.error("Falha ao baixar %s: %s", url, exc)
        return None, None
