from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
IMAGE_CACHE_DIR = PROJECT_ROOT / "data" / "images"


@dataclass
class PageContent:
    page_number: int
    text: str
    has_table: bool
    has_numbers: bool
    image_path: str | None = None


def _require_fitz():
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise RuntimeError("PyMuPDF nao esta instalado. Rode: pip install -r requirements.txt") from exc
    return fitz


def is_text_corrupted(text: str) -> bool:
    if not text.strip():
        return True
    control_chars = sum(1 for char in text if ord(char) < 32 and char not in "\n\r\t")
    replacement_chars = text.count("\ufffd")
    strange_ratio = (control_chars + replacement_chars) / max(len(text), 1)
    return strange_ratio > 0.08


def _looks_operational(text: str) -> bool:
    text_lower = text.lower()
    keywords = (
        "lancamento",
        "lancamentos",
        "lançamento",
        "lançamentos",
        "venda",
        "vendas",
        "unidade",
        "unidades",
        "vgv",
        "estoque",
        "vso",
        "operacional",
        "resultado",
    )
    return any(keyword in text_lower for keyword in keywords)


def extract_pages(pdf_path: str | Path) -> list[PageContent]:
    """Extrai texto por pagina preservando o contexto para o chunker."""
    fitz = _require_fitz()
    path = Path(pdf_path)
    pages: list[PageContent] = []

    try:
        doc = fitz.open(path)
        logger.info("PDF aberto: %s paginas - %s", len(doc), path)
        for index, page in enumerate(doc):
            text = page.get_text("text")
            has_numbers = sum(1 for char in text if char.isdigit()) > 20
            pages.append(
                PageContent(
                    page_number=index + 1,
                    text=text,
                    has_table=_looks_operational(text),
                    has_numbers=has_numbers,
                )
            )
        doc.close()
    except Exception:
        logger.exception("Erro ao extrair PDF %s", path)
        raise

    return pages


def rasterize_page(pdf_path: str | Path, page_number: int, dpi: int = 150) -> str:
    """Rasteriza uma pagina para apoiar OCR ou entrada visual do LLM."""
    fitz = _require_fitz()
    IMAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    output_path = IMAGE_CACHE_DIR / f"{Path(pdf_path).stem}_page_{page_number}.png"

    doc = fitz.open(pdf_path)
    page = doc[page_number - 1]
    zoom = dpi / 72
    matrix = fitz.Matrix(zoom, zoom)
    pixmap = page.get_pixmap(matrix=matrix)
    pixmap.save(output_path)
    doc.close()
    return str(output_path)


def ocr_page(pdf_path: str | Path, page_number: int) -> str:
    """OCR opcional para PDFs escaneados."""
    try:
        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore
    except ImportError as exc:
        raise RuntimeError("OCR requer pytesseract e Pillow instalados") from exc

    image_path = rasterize_page(pdf_path, page_number, dpi=300)
    return pytesseract.image_to_string(Image.open(image_path), lang="por", config="--psm 6")
