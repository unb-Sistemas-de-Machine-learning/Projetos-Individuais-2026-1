from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass

from .pdf_reader import PageContent

logger = logging.getLogger(__name__)

OPERATIONAL_KEYWORDS = (
    "lancamento",
    "lancamentos",
    "unidades lancadas",
    "vgv lancado",
    "vendas contratadas",
    "vendas liquidas",
    "vgv vendido",
    "vgv de vendas",
    "vso",
    "velocidade de vendas",
    "estoque",
    "banco de terrenos",
    "entregas",
    "unidades entregues",
    "trimestre",
    "acumulado",
    "previa operacional",
    "resultado operacional",
)

PERIOD_KEYWORDS = tuple(f"{tri}t{year}" for year in range(20, 31) for tri in range(1, 5))


@dataclass
class DocumentChunk:
    source_pages: list[int]
    combined_text: str
    chunk_type: str
    token_estimate: int


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return ascii_text.lower()


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def identify_operational_pages(pages: list[PageContent]) -> list[PageContent]:
    relevant: list[PageContent] = []

    for page in pages:
        text_lower = normalize_text(page.text)
        keyword_count = sum(1 for keyword in OPERATIONAL_KEYWORDS if keyword in text_lower)
        period_count = sum(1 for keyword in PERIOD_KEYWORDS if keyword in text_lower)

        if page.has_numbers and (keyword_count >= 2 or (keyword_count >= 1 and period_count >= 1)):
            relevant.append(page)
            logger.debug(
                "Pagina %s selecionada (%s keywords, %s periodos)",
                page.page_number,
                keyword_count,
                period_count,
            )

    logger.info("%s/%s paginas selecionadas como operacionais", len(relevant), len(pages))
    return relevant


def create_chunks(pages: list[PageContent], max_tokens: int = 6000) -> list[DocumentChunk]:
    operational = identify_operational_pages(pages)
    if not operational:
        logger.warning("Nenhuma pagina operacional detectada. Usando full scan.")
        operational = pages

    chunks: list[DocumentChunk] = []
    current_pages: list[int] = []
    current_text = ""

    for page in operational:
        page_text = f"=== PAGINA {page.page_number} ===\n{page.text.strip()}"
        candidate = f"{current_text}\n\n{page_text}".strip()

        if current_pages and estimate_tokens(candidate) > max_tokens:
            chunks.append(
                DocumentChunk(
                    source_pages=current_pages[:],
                    combined_text=current_text,
                    chunk_type="operational_data",
                    token_estimate=estimate_tokens(current_text),
                )
            )
            current_pages = [page.page_number]
            current_text = page_text
        else:
            current_pages.append(page.page_number)
            current_text = candidate

    if current_pages:
        chunks.append(
            DocumentChunk(
                source_pages=current_pages,
                combined_text=current_text,
                chunk_type="operational_data",
                token_estimate=estimate_tokens(current_text),
            )
        )

    logger.info(
        "Chunking completo: %s chunks, ~%s tokens",
        len(chunks),
        sum(chunk.token_estimate for chunk in chunks),
    )
    return chunks

