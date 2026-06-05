"""
Downloader: fetch a PDF from a URL and persist it to local storage.
"""
import logging
from pathlib import Path

import requests

from app.config import REQUEST_HEADERS, REQUEST_TIMEOUT, STORAGE_PATH
from app.utils.hashing import hash_url

logger = logging.getLogger(__name__)


def download_pdf(url: str) -> Path | None:
    """
    Download a PDF from *url* to STORAGE_PATH.

    The filename is derived from the SHA-256 of the URL so it is
    deterministic and collision-free.

    Returns the local Path on success, None on failure.
    """
    filename = hash_url(url) + ".pdf"
    dest: Path = STORAGE_PATH / filename

    if dest.exists():
        logger.debug("PDF already on disk: %s", dest)
        return dest

    try:
        resp = requests.get(
            url,
            headers=REQUEST_HEADERS,
            timeout=REQUEST_TIMEOUT,
            stream=True,
        )
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "")
        if "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
            logger.warning(
                "URL does not appear to be a PDF (%s): %s", content_type, url
            )
            return None

        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        logger.info("Downloaded PDF → %s", dest)
        return dest

    except requests.RequestException as exc:
        logger.error("Failed to download %s: %s", url, exc)
        return None
