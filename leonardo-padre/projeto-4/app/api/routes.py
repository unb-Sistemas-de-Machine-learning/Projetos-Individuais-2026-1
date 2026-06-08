"""Rotas da API REST."""
from collections.abc import Generator

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.models import MetricaOperacional
from app.database.session import get_session

router = APIRouter()


def get_db() -> Generator[Session, None, None]:
    session = get_session()
    try:
        yield session
    finally:
        session.close()


@router.get("/health", summary="Verificação de saúde da API")
def health():
    return {"status": "ok"}


@router.get("/api/conjuntura", summary="Consultar métricas operacionais")
def conjuntura(
    empresa: str | None = Query(default=None),
    ano: int | None = Query(default=None),
    trimestre: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(MetricaOperacional)
    if empresa:
        q = q.filter(MetricaOperacional.empresa.ilike(f"%{empresa}%"))
    if ano:
        q = q.filter(MetricaOperacional.ano == ano)
    if trimestre:
        q = q.filter(MetricaOperacional.trimestre == trimestre)
    registros = q.order_by(
        MetricaOperacional.empresa,
        MetricaOperacional.ano.desc(),
        MetricaOperacional.trimestre.desc(),
    ).all()
    return [
        {
            "id": r.id, "empresa": r.empresa, "ano": r.ano, "trimestre": r.trimestre,
            "lancamentos_unidades": r.lancamentos_unidades,
            "lancamentos_vgv_mi": r.lancamentos_vgv_mi,
            "vendas_unidades": r.vendas_unidades,
            "vendas_vgv_mi": r.vendas_vgv_mi,
            "entregas_unidades": r.entregas_unidades,
            "estoque_unidades": r.estoque_unidades,
            "estoque_vgv_mi": r.estoque_vgv_mi,
            "vso": r.vso,
        }
        for r in registros
    ]
