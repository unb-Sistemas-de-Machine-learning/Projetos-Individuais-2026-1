"""Engine SQLAlchemy e fábrica de sessões."""
import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import DATABASE_URL
from app.database.models import Base

logger = logging.getLogger(__name__)
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def _ensure_unique_constraints() -> None:
    if engine.dialect.name != "postgresql":
        return

    with engine.connect() as conn:
        try:
            conn.execute(text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1
                        FROM pg_constraint c
                        JOIN pg_class t ON c.conrelid = t.oid
                        WHERE c.conname = 'uq_metrica_periodo'
                          AND t.relname = 'metricas_operacionais'
                    ) THEN
                        ALTER TABLE metricas_operacionais
                        ADD CONSTRAINT uq_metrica_periodo UNIQUE (empresa, ano, trimestre);
                    END IF;
                END$$;
                """
            ))
            conn.commit()
        except Exception as exc:
            logger.warning(
                "Falha ao garantir constraint uq_metrica_periodo: %s",
                exc,
            )


def init_db() -> None:
    """Cria todas as tabelas (idempotente)."""
    Base.metadata.create_all(bind=engine)
    #_ensure_unique_constraints()


def get_session() -> Session:
    return SessionLocal()
