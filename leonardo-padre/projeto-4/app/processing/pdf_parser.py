"""
PDF Parser: extract text page-by-page using PyMuPDF (fitz).
"""
import logging
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


@dataclass
class PageText:
    page_number: int  # 1-indexed
    text: str


def parse_pdf(path: Path) -> list[PageText]:
    """
    Open a PDF and return a list of PageText, one per page.
    Pages with no readable text are included with an empty string.
    """
    pages: list[PageText] = []
    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        logger.error("Could not open PDF %s: %s", path, exc)
        return pages

    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        pages.append(PageText(page_number=i, text=text or ""))

    doc.close()
    logger.debug("Parsed %d pages from %s", len(pages), path.name)
    return pages
