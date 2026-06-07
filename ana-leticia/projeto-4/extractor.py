"""
extractor.py — Motor de Extração UDA com LLM (Claude)
Implementa as duas estratégias de chunking: Full-Scan e Chunking Semântico.
Usa o contrato semântico de models.py para validar a saída do LLM.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
from enum import Enum
from typing import Optional

import anthropic
import pymupdf  # PyMuPDF

from models import DadosOperacionais, SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# ── Cliente Anthropic ─────────────────────────────────────────────────────────

_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY não configurada")
        _client = anthropic.Anthropic(api_key=api_key)
    return _client


# ── Estratégia de Chunking ────────────────────────────────────────────────────

class ChunkingStrategy(str, Enum):
    FULL_SCAN = "full_scan"
    SEMANTIC_CHUNKING = "semantic_chunking"


# Palavras-chave que indicam seções com dados operacionais
OPERATIONAL_KEYWORDS = [
    "lançamentos", "lancamentos", "vendas contratadas", "vendas líquidas",
    "vso", "velocidade de vendas", "estoque", "landbank", "banco de terrenos",
    "unidades", "vgv", "valor geral de vendas", "prévia operacional",
    "resultado operacional", "desempenho operacional",
]

MAX_FULL_SCAN_PAGES = 30  # Documentos maiores usam chunking


# ── Parsing do PDF ────────────────────────────────────────────────────────────

def _extract_text_by_page(pdf_bytes: bytes) -> list[str]:
    """Extrai texto página por página usando PyMuPDF."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages = []
    for page in doc:
        pages.append(page.get_text("text"))
    doc.close()
    return pages


def _score_page(text: str) -> float:
    """Pontua relevância operacional de uma página (0–1)."""
    text_lower = text.lower()
    hits = sum(1 for kw in OPERATIONAL_KEYWORDS if kw in text_lower)
    # Bônus por presença de padrões numéricos relevantes (R$, %)
    num_matches = len(re.findall(r"r\$\s*[\d.,]+|[\d.]+\s*(?:mil|bi|mm)", text_lower))
    score = (hits * 2 + num_matches) / (len(OPERATIONAL_KEYWORDS) * 2 + 20)
    return min(score, 1.0)


def _select_relevant_pages(pages: list[str], top_n: int = 8) -> list[tuple[int, str]]:
    """
    Chunking Semântico: seleciona as N páginas mais relevantes
    com base em palavras-chave operacionais.
    """
    scored = [(i, page, _score_page(page)) for i, page in enumerate(pages)]
    scored.sort(key=lambda x: x[2], reverse=True)
    top = scored[:top_n]
    # Reordena por número de página para contexto coerente
    top.sort(key=lambda x: x[0])
    return [(i, page) for i, page, _ in top]


def extract_text_for_llm(
    pdf_bytes: bytes,
    strategy: ChunkingStrategy = ChunkingStrategy.SEMANTIC_CHUNKING,
) -> tuple[str, ChunkingStrategy]:
    """
    Extrai e prepara o texto do PDF para envio ao LLM.
    Retorna (texto_preparado, estrategia_usada).
    """
    pages = _extract_text_by_page(pdf_bytes)
    n_pages = len(pages)
    logger.info("PDF com %d páginas", n_pages)

    # Força Full-Scan para documentos curtos
    if n_pages <= MAX_FULL_SCAN_PAGES and strategy == ChunkingStrategy.FULL_SCAN:
        text = "\n\n--- PÁGINA {} ---\n\n".join(pages)
        text = "\n\n".join(
            f"--- PÁGINA {i+1} ---\n{p}" for i, p in enumerate(pages)
        )
        return text, ChunkingStrategy.FULL_SCAN

    # Chunking Semântico para documentos longos ou quando solicitado
    relevant = _select_relevant_pages(pages, top_n=min(10, n_pages))
    chunks = []
    for page_num, page_text in relevant:
        if page_text.strip():
            chunks.append(f"--- PÁGINA {page_num + 1} (RELEVANTE) ---\n{page_text}")
    text = "\n\n".join(chunks)
    logger.info("Chunking semântico: %d/%d páginas selecionadas", len(relevant), n_pages)
    return text, ChunkingStrategy.SEMANTIC_CHUNKING


# ── Chamada ao LLM ────────────────────────────────────────────────────────────

def _build_user_prompt(
    document_text: str,
    empresa: str,
    ano: int,
    trimestre: str,
) -> str:
    return f"""
Extraia os dados operacionais do documento abaixo.

EMPRESA: {empresa}
PERÍODO: {trimestre} de {ano}

DOCUMENTO:
{document_text[:60_000]}

Retorne APENAS o JSON conforme o schema. Se não encontrar um campo, use null.
Lembre-se: extraia valores ABSOLUTOS, nunca percentuais de variação.
""".strip()


def call_llm(
    document_text: str,
    empresa: str,
    ano: int,
    trimestre: str,
    model: str = "claude-opus-4-5",
    max_retries: int = 2,
) -> dict | None:
    """
    Chama o LLM com o contrato semântico e retorna o JSON extraído.
    Implementa retry com fallback de prompt mais restritivo.
    """
    client = get_client()
    user_prompt = _build_user_prompt(document_text, empresa, ano, trimestre)

    for attempt in range(max_retries + 1):
        try:
            response = client.messages.create(
                model=model,
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            raw = response.content[0].text.strip()

            # Remove possíveis blocos de markdown
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)

            return json.loads(raw)

        except json.JSONDecodeError as e:
            logger.warning("Tentativa %d: JSON inválido do LLM: %s", attempt + 1, e)
            if attempt == max_retries:
                logger.error("Falha definitiva na extração JSON para %s %s", empresa, trimestre)
                return None
        except anthropic.APIError as e:
            logger.error("Erro na API Anthropic: %s", e)
            return None

    return None


# ── Pipeline de extração completo ─────────────────────────────────────────────

def extract_from_pdf(
    pdf_bytes: bytes,
    empresa: str,
    ano: int,
    trimestre: str,
    strategy: ChunkingStrategy = ChunkingStrategy.SEMANTIC_CHUNKING,
) -> Optional[DadosOperacionais]:
    """
    Pipeline completo: PDF bytes → DadosOperacionais validados.
    Retorna None se a extração falhar ou os dados não passarem na validação.
    """
    # 1. Extrair e chunkar o texto
    try:
        document_text, used_strategy = extract_text_for_llm(pdf_bytes, strategy)
    except Exception as e:
        logger.error("Erro ao parsear PDF: %s", e)
        return None

    if not document_text.strip():
        logger.warning("PDF sem texto extraível para %s %s", empresa, trimestre)
        return None

    logger.info(
        "Extraindo com estratégia %s para %s %s (%d chars)",
        used_strategy, empresa, trimestre, len(document_text)
    )

    # 2. Chamar LLM
    raw_json = call_llm(document_text, empresa, ano, trimestre)
    if raw_json is None:
        return None

    # 3. Validar com contrato semântico Pydantic
    try:
        # Garante que os metadados conhecidos sobrescrevem possíveis alucinações
        raw_json["empresa"] = empresa
        raw_json["ano"] = ano
        raw_json["trimestre"] = trimestre

        dados = DadosOperacionais(**raw_json)
        logger.info("Extração validada com sucesso: %s %s", empresa, trimestre)
        return dados

    except Exception as e:
        logger.error("Falha na validação do contrato semântico: %s | JSON: %s", e, raw_json)
        return None
