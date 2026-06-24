"""
Conexão e ciclo de vida do banco de dados.

Por que SQLite por padrão (e não Postgres) neste estágio: o desafio
prioriza validar a extração semântica (Fases 1-2 do plan.md) antes de
qualquer decisão de infraestrutura de banco. SQLite roda sem servidor
externo, o que mantém o ciclo local rápido. Trocar para Postgres em
produção é só mudar a variável de ambiente `DATABASE_URL` — o restante
do código (orm.py, pipeline.py, api/) não depende do dialeto.
"""

from collections.abc import Generator

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.models.orm import Base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/conjuntura.db")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    """Cria as tabelas que ainda não existem no banco. Operação idempotente."""
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Gerador de sessão para uso como dependency do FastAPI (ver Fase 4)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
