"""Orquestra a camada de extração: parsing -> chunking -> LLM -> contrato.

Recebe os bytes de um PDF e devolve registros já validados pelo contrato semântico,
mais metadados da extração (estratégia de segmentação, tokens economizados) para
auditoria.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import llm, parsing
from .contracts import ConjunturaRecord


@dataclass
class ExtractionOutcome:
    registros: list[ConjunturaRecord]
    strategy: str
    n_chars_total: int
    n_chars_sent: int
    llm_mode: str


def extract_from_pdf(pdf_bytes: bytes, empresa_hint: Optional[str] = None) -> ExtractionOutcome:
    """Pipeline de extração de um único documento."""
    from .config import SETTINGS

    parsed = parsing.prepare_for_llm(pdf_bytes)
    envelope = llm.extract_records(parsed.text_to_send, empresa_hint=empresa_hint)
    return ExtractionOutcome(
        registros=envelope.registros,
        strategy=parsed.strategy,
        n_chars_total=parsed.n_chars_total,
        n_chars_sent=parsed.n_chars_sent,
        llm_mode=SETTINGS.llm_mode,
    )
