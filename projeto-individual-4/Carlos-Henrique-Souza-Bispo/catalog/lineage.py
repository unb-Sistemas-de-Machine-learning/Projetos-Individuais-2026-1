from __future__ import annotations

from .catalog_db import get_session
from .models import DataLineage


def get_lineage_for_dados(dados_operacionais_id: int) -> list[DataLineage]:
    """Retorna os eventos de linhagem associados a um registro operacional."""
    with get_session() as session:
        return (
            session.query(DataLineage)
            .filter(DataLineage.dados_operacionais_id == dados_operacionais_id)
            .order_by(DataLineage.timestamp.desc())
            .all()
        )

