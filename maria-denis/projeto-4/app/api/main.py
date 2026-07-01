"""
API REST DO CATÁLOGO DE CONJUNTURA HABITACIONAL
=================================================
Exponha os dados extraídos pelo pipeline via FastAPI. A documentação
interativa (Swagger UI) é gerada automaticamente em `/docs` — as
`description` dos parâmetros abaixo aparecem lá como guia de uso.

Endpoints:
- GET /api/conjuntura      — consulta de métricas (filtros opcionais)
- GET /api/documentos/{id}/linhagem — rastreia a origem de um documento
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db, init_db
from app.models.orm import Documento, Metrica


@asynccontextmanager
async def _lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Conjuntura Habitacional — Catálogo UDA",
    description=(
        "Catálogo auditável de métricas operacionais e financeiras de incorporadoras "
        "de imóveis brasileiras, extraídas automaticamente via Claude API a partir de "
        "documentos de RI (prévias operacionais, releases de resultado, apresentações)."
    ),
    version="1.0.0",
    lifespan=_lifespan,
)


@app.get(
    "/api/conjuntura",
    summary="Consulta métricas do catálogo",
    response_model=list[dict],
)
def conjuntura(
    empresa: Optional[str] = Query(
        default=None,
        description="Filtra pelo nome da incorporadora (ex: 'MRV', 'Direcional').",
    ),
    ano: Optional[int] = Query(
        default=None,
        description="Filtra pelo ano civil do trimestre (ex: 2026).",
    ),
    trimestre: Optional[int] = Query(
        default=None,
        description="Filtra pelo trimestre (1 a 4).",
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
        description="Número máximo de registros retornados (padrão: 100, máximo: 500).",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Deslocamento para paginação.",
    ),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Retorna métricas operacionais e financeiras do catálogo com filtros opcionais."""
    q = db.query(Metrica)
    if empresa:
        q = q.filter(Metrica.empresa.ilike(f"%{empresa}%"))
    if ano:
        q = q.filter(Metrica.ano == ano)
    if trimestre:
        q = q.filter(Metrica.trimestre == trimestre)

    metricas = q.offset(offset).limit(limit).all()
    return [_metrica_to_dict(m) for m in metricas]


@app.get(
    "/api/documentos/{doc_id}/linhagem",
    summary="Rastreia a linhagem de um documento",
    response_model=dict,
)
def linhagem_documento(
    doc_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retorna o documento de origem e todas as métricas extraídas dele."""
    doc = db.query(Documento).filter(Documento.id == doc_id).first()
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Documento {doc_id} não encontrado.")
    return {
        "id": doc.id,
        "empresa": doc.empresa,
        "url_origem": doc.url_origem,
        "hash_sha256": doc.hash_sha256,
        "tipo_documento": doc.tipo_documento,
        "data_publicacao": doc.data_publicacao,
        "data_processamento": doc.data_processamento,
        "metricas": [_metrica_to_dict(m) for m in doc.metricas],
    }


def _metrica_to_dict(m: Metrica) -> dict[str, Any]:
    return {
        "id": m.id,
        "documento_id": m.documento_id,
        "empresa": m.empresa,
        "ticker": m.ticker,
        "ano": m.ano,
        "trimestre": m.trimestre,
        "lancamentos_rs_milhoes": m.lancamentos_rs_milhoes,
        "vendas_liquidas_rs_milhoes": m.vendas_liquidas_rs_milhoes,
        "unidades_lancadas": m.unidades_lancadas,
        "unidades_vendidas": m.unidades_vendidas,
        "vso_percentual": m.vso_percentual,
        "geracao_caixa_rs_milhoes": m.geracao_caixa_rs_milhoes,
        "divida_liquida_rs_milhoes": m.divida_liquida_rs_milhoes,
        "margem_bruta_percentual": m.margem_bruta_percentual,
        "lucro_liquido_rs_milhoes": m.lucro_liquido_rs_milhoes,
        "pagina_fonte": m.pagina_fonte,
        "confianca_extracao": m.confianca_extracao,
        "observacoes": m.observacoes,
    }
