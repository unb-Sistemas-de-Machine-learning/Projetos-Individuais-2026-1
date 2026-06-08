"""Parsing de PDF e estratégia de segmentação (Chunking & Parsing).

Decisão de arquitetura (ver ADR-003): **estratégia híbrida**.
  * Documentos curtos (<= `full_scan_char_threshold`): **Full-Scan** — manda o texto
    inteiro ao LLM. Prévias operacionais costumam ser curtas, e o full-scan preserva
    todo o contexto (rótulos + tabelas) sem risco de cortar uma métrica ao meio.
  * Documentos longos: **Chunking semântico** — segmenta por blocos e mantém apenas
    os trechos que contêm tabelas operacionais/financeiras antes de acionar o LLM,
    cortando custo de tokens e latência.

O parsing usa PyMuPDF (fitz), sem coordenadas fixas: extrai texto corrido, que é
robusto tanto a layout em tabela quanto a slides.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import SETTINGS

# Termos que sinalizam que um bloco carrega métricas relevantes (lançamentos/vendas).
RELEVANCE_KEYWORDS = (
    "lancament", "lançament", "venda", "vgv", "vso", "distrato",
    "unidade", "landbank", "banco de terreno", "r$", "operacional",
)


def extract_text(pdf_bytes: bytes) -> str:
    """Extrai o texto de um PDF (em memória) com PyMuPDF.

    Concatena as páginas com marcadores, o que ajuda o LLM a situar contexto e
    preserva a ordem de leitura sem depender de coordenadas.
    """
    import fitz  # PyMuPDF — import tardio

    parts: list[str] = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for i, page in enumerate(doc):
            parts.append(f"\n--- página {i + 1} ---\n{page.get_text()}")
    return "".join(parts).strip()


def _split_blocks(text: str) -> list[str]:
    """Quebra o texto em blocos por linhas em branco (proxy de seções)."""
    blocks = re.split(r"\n\s*\n", text)
    return [b.strip() for b in blocks if b.strip()]


def _is_relevant(block: str) -> bool:
    low = block.lower()
    return any(k in low for k in RELEVANCE_KEYWORDS)


@dataclass
class ParseResult:
    """Resultado do parsing + decisão de segmentação."""

    strategy: str           # "full_scan" | "semantic_chunk"
    text_to_send: str       # texto efetivamente enviado ao LLM
    full_text: str          # texto integral (para auditoria/observações)
    n_chars_total: int
    n_chars_sent: int


def prepare_for_llm(pdf_bytes: bytes, threshold: int | None = None) -> ParseResult:
    """Faz o parsing e decide entre full-scan e chunking semântico."""
    threshold = threshold if threshold is not None else SETTINGS.full_scan_char_threshold
    full_text = extract_text(pdf_bytes)

    if len(full_text) <= threshold:
        return ParseResult(
            strategy="full_scan",
            text_to_send=full_text,
            full_text=full_text,
            n_chars_total=len(full_text),
            n_chars_sent=len(full_text),
        )

    # Documento longo: mantém só os blocos com sinais de métricas.
    relevant = [b for b in _split_blocks(full_text) if _is_relevant(b)]
    chunked = "\n\n".join(relevant) if relevant else full_text
    return ParseResult(
        strategy="semantic_chunk",
        text_to_send=chunked,
        full_text=full_text,
        n_chars_total=len(full_text),
        n_chars_sent=len(chunked),
    )
