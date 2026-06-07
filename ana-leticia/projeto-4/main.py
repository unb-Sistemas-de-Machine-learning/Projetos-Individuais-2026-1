"""
main.py — API REST (Camada de Serviço)
Expõe os dados extraídos via endpoints filtráveis por empresa, ano e trimestre.
Inclui endpoints administrativos para disparar o pipeline manualmente.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from database import init_db, query_conjuntura, get_conn
from scheduler import start_scheduler, run_pipeline

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# ── Lifespan (startup/shutdown) ───────────────────────────────────────────────

_scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler
    init_db()
    _scheduler = start_scheduler()
    logger.info("API e Scheduler iniciados")
    yield
    if _scheduler:
        _scheduler.shutdown(wait=False)
    logger.info("API encerrada")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="UDA Pipeline — Conjuntura Habitacional",
    description=(
        "API para consulta de dados operacionais extraídos automaticamente "
        "das Centrais de Resultados (RI) das principais incorporadoras brasileiras."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Response models ───────────────────────────────────────────────────────────

class DadosConjunturaResponse(BaseModel):
    empresa: str
    ano: int
    trimestre: str
    lancamentos_valor: Optional[float]
    lancamentos_unidades: Optional[int]
    vendas_valor: Optional[float]
    vendas_unidades: Optional[int]
    vso_percentual: Optional[float]
    estoque_valor: Optional[float]
    estoque_unidades: Optional[int]
    landbank_valor: Optional[float]
    segmento: Optional[str]
    extraction_notes: Optional[str]
    # Linhagem
    source_pdf_url: str
    pdf_url: str
    extracted_at: str
    processed_at: str


class PipelineStatusResponse(BaseModel):
    status: str
    message: str


class CatalogEntry(BaseModel):
    id: int
    empresa: str
    ano: int
    trimestre: str
    tipo: str
    source_url: str
    processed_at: str
    file_hash: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/", tags=["Health"])
def health():
    return {"status": "ok", "service": "UDA Pipeline — Conjuntura Habitacional"}


@app.get(
    "/api/conjuntura",
    response_model=list[DadosConjunturaResponse],
    summary="Consulta dados operacionais",
    tags=["Conjuntura"],
)
def get_conjuntura(
    empresa: Optional[str] = Query(
        None,
        description="Filtro por empresa (ex: MRV, CURY, TENDA)",
        example="MRV",
    ),
    ano: Optional[int] = Query(
        None,
        description="Filtro por ano (ex: 2025)",
        ge=2020,
        le=2035,
    ),
    trimestre: Optional[str] = Query(
        None,
        description="Filtro por trimestre no formato NTaa (ex: 3T25)",
        pattern=r"^\dT\d{2}$",
    ),
):
    """
    Retorna dados operacionais consolidados das incorporadoras.

    Exemplos de uso:
    - `/api/conjuntura` — todos os dados
    - `/api/conjuntura?empresa=MRV` — apenas MRV
    - `/api/conjuntura?empresa=MRV&ano=2025&trimestre=3T25` — MRV no 3T25
    - `/api/conjuntura?ano=2025` — todas as empresas em 2025
    """
    rows = query_conjuntura(empresa=empresa, ano=ano, trimestre=trimestre)
    if not rows:
        raise HTTPException(
            status_code=404,
            detail="Nenhum dado encontrado para os filtros informados.",
        )
    return rows


@app.get(
    "/api/conjuntura/empresas",
    summary="Lista empresas disponíveis",
    tags=["Conjuntura"],
)
def list_empresas():
    """Retorna a lista de empresas com dados no banco."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT empresa FROM operational_data ORDER BY empresa"
        ).fetchall()
    return {"empresas": [r["empresa"] for r in rows]}


@app.get(
    "/api/conjuntura/periodos",
    summary="Lista períodos disponíveis",
    tags=["Conjuntura"],
)
def list_periodos(empresa: Optional[str] = Query(None)):
    """Retorna anos e trimestres disponíveis, opcionalmente filtrado por empresa."""
    sql = "SELECT DISTINCT ano, trimestre FROM operational_data"
    params = []
    if empresa:
        sql += " WHERE empresa = ?"
        params.append(empresa.upper())
    sql += " ORDER BY ano DESC, trimestre DESC"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return {"periodos": [{"ano": r["ano"], "trimestre": r["trimestre"]} for r in rows]}


@app.get(
    "/api/catalogo",
    response_model=list[CatalogEntry],
    summary="Catálogo de documentos (linhagem)",
    tags=["Linhagem"],
)
def get_catalogo(
    empresa: Optional[str] = Query(None),
    ano: Optional[int] = Query(None),
):
    """
    Retorna o catálogo completo de documentos processados com metadados de linhagem.
    Permite rastrear cada dado até o PDF original.
    """
    sql = "SELECT * FROM document_catalog WHERE 1=1"
    params = []
    if empresa:
        sql += " AND empresa = ?"
        params.append(empresa.upper())
    if ano:
        sql += " AND ano = ?"
        params.append(ano)
    sql += " ORDER BY processed_at DESC"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@app.get(
    "/api/pipeline/status",
    summary="Status do scheduler",
    tags=["Administração"],
)
def pipeline_status():
    """Retorna informações sobre o scheduler e os últimos runs."""
    with get_conn() as conn:
        runs = conn.execute(
            "SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 5"
        ).fetchall()
    next_run = None
    if _scheduler:
        jobs = _scheduler.get_jobs()
        if jobs:
            next_run = str(jobs[0].next_run_time)
    return {
        "scheduler_running": _scheduler is not None and _scheduler.running,
        "next_run": next_run,
        "last_runs": [dict(r) for r in runs],
    }


@app.post(
    "/api/pipeline/trigger",
    response_model=PipelineStatusResponse,
    summary="Dispara o pipeline manualmente",
    tags=["Administração"],
)
def trigger_pipeline(background_tasks: BackgroundTasks):
    """
    Dispara uma execução imediata do pipeline em background.
    Útil para testes e reprocessamentos manuais.
    """
    background_tasks.add_task(run_pipeline)
    return PipelineStatusResponse(
        status="triggered",
        message="Pipeline iniciado em background. Consulte /api/pipeline/status para acompanhar.",
    )


@app.post(
    "/api/pipeline/ingest-url",
    response_model=PipelineStatusResponse,
    summary="Ingere um PDF específico por URL",
    tags=["Administração"],
)
def ingest_url(
    background_tasks: BackgroundTasks,
    url: str = Query(..., description="URL do PDF a ser processado"),
    empresa: str = Query(..., description="Nome da empresa (ex: MRV)"),
    ano: int = Query(..., ge=2020, le=2035),
    trimestre: str = Query(..., pattern=r"^\dT\d{2}$", description="Ex: 3T25"),
):
    """
    Permite ingestão avulsa de um PDF específico.
    Ideal para backfill de dados históricos ou testes.
    """
    from crawler import DiscoveredPDF
    from scheduler import ingest_document

    pdf_info = DiscoveredPDF(
        url=url,
        empresa=empresa.upper(),
        ano=ano,
        trimestre=trimestre.upper(),
        tipo="previa_operacional",
    )
    background_tasks.add_task(ingest_document, pdf_info)
    return PipelineStatusResponse(
        status="triggered",
        message=f"Ingestão de {url} iniciada em background.",
    )


# ── Execução direta ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("ENV", "production") == "development",
    )
