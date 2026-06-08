"""Configuração central do pipeline.

Lê variáveis de ambiente com defaults seguros para que o pipeline rode offline,
sem chave de API, durante avaliação e testes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Raiz do projeto-4 (este arquivo é src/uda/config.py).
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_PDF_DIR = DATA_DIR / "raw_pdfs"
CONFIG_DIR = PROJECT_ROOT / "config"


@dataclass(frozen=True)
class Settings:
    """Parâmetros de runtime do pipeline."""

    # "offline" = extrator determinístico (sem custo de API, usado em testes/CI).
    # "live"    = chama a API do provedor (Claude por padrão).
    llm_mode: str = os.getenv("UDA_LLM_MODE", "offline")

    llm_provider: str = os.getenv("UDA_LLM_PROVIDER", "anthropic")
    llm_model: str = os.getenv("UDA_LLM_MODEL", "claude-sonnet-4-6")
    anthropic_api_key: str | None = os.getenv("ANTHROPIC_API_KEY")

    catalog_path: Path = DATA_DIR / "catalog.db"
    sources_path: Path = CONFIG_DIR / "sources.yaml"

    # Acima deste tamanho de texto (caracteres) usamos chunking semântico em vez de full-scan.
    full_scan_char_threshold: int = int(os.getenv("UDA_FULLSCAN_THRESHOLD", "12000"))

    def ensure_dirs(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        RAW_PDF_DIR.mkdir(parents=True, exist_ok=True)


SETTINGS = Settings()
