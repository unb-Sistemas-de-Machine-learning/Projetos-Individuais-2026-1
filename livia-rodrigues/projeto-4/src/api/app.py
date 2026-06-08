"""Camada de Serviço — API REST (camada obrigatória C).

Expõe os dados consolidados (com linhagem) por empresa e período. Contrato claro
e filtros explícitos, conforme o exemplo da especificação:

    GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3
"""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Query

from ..uda.catalog import Catalog

app = FastAPI(
    title="Conjuntura do Setor Habitacional — API UDA",
    description="Métricas operacionais absolutas de incorporadoras, com linhagem até o PDF de origem.",
    version="1.0.0",
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/conjuntura")
def conjuntura(
    empresa: Optional[str] = Query(None, description="Nome da incorporadora, ex.: MRV"),
    ano: Optional[int] = Query(None, description="Ano de referência, ex.: 2025"),
    trimestre: Optional[int] = Query(None, ge=1, le=4, description="Trimestre 1-4"),
) -> dict:
    """Retorna os registros que casam com os filtros, cada um com sua linhagem."""
    with Catalog() as catalog:
        registros = catalog.query_conjuntura(empresa=empresa, ano=ano, trimestre=trimestre)
    return {
        "filtros": {"empresa": empresa, "ano": ano, "trimestre": trimestre},
        "total": len(registros),
        "registros": registros,
    }


@app.get("/api/empresas")
def empresas() -> dict:
    """Lista as empresas com dados no catálogo."""
    with Catalog() as catalog:
        return {"empresas": catalog.list_empresas()}


@app.get("/api/documentos")
def documentos() -> dict:
    """Catálogo de documentos ingeridos (linhagem e status de processamento)."""
    with Catalog() as catalog:
        return {"documentos": catalog.documents()}
