"""
Centralização de toda configuração via variáveis de ambiente.

Carregar aqui (e só aqui) garante que os outros módulos não leiam
`os.getenv` diretamente — facilita testes, que podem monkeypatch
`app.config` sem precisar manipular `os.environ` diretamente.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./data/conjuntura.db")
POLLING_INTERVAL_HOURS: int = int(os.getenv("POLLING_INTERVAL_HOURS", "24"))
RAW_PDF_DIR: str = os.getenv("RAW_PDF_DIR", "./data/pdfs")
