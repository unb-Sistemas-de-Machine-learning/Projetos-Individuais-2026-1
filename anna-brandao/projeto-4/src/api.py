"""
api.py — Camada de Serviço REST (FastAPI)
==========================================
Expõe os dados operacionais extraídos via endpoints REST/JSON.

Endpoints:
- GET  /api/conjuntura          → dados filtráveis por empresa/ano/trimestre
- GET  /api/conjuntura/{id}     → registro individual
- GET  /api/catalogo            → lista de PDFs processados (linhagem)
- POST /api/ingestao/manual     → dispara processamento de um PDF por URL
- GET  /api/status              → saúde do pipeline
"""

import os
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from loguru import logger
from pydantic import BaseModel, HttpUrl

from .catalog import DataCatalog, RegistroOperacional
from .extractor import PDFExtractor


# ---------------------------------------------------------------------------
# Schemas de resposta da API
# ---------------------------------------------------------------------------

class RegistroResponse(BaseModel):
    id: int
    empresa: str
    ano: int
    trimestre: str  # ex: "3T2025"
    lancamentos_unidades: Optional[int]
    lancamentos_vgv_mi: Optional[float]
    vendas_unidades: Optional[int]
    vendas_vgv_mi: Optional[float]
    entregas_unidades: Optional[int]
    estoque_unidades: Optional[int]
    estoque_vgv_mi: Optional[float]
    source_pdf_url: str
    source_pdf_hash: str
    extracted_at: str

    @classmethod
    def from_orm(cls, reg: RegistroOperacional) -> "RegistroResponse":
        return cls(
            id=reg.id,
            empresa=reg.empresa,
            ano=reg.ano,
            trimestre=f"{reg.trimestre}T{reg.ano}",
            lancamentos_unidades=reg.lancamentos_unidades,
            lancamentos_vgv_mi=reg.lancamentos_vgv_mi,
            vendas_unidades=reg.vendas_unidades,
            vendas_vgv_mi=reg.vendas_vgv_mi,
            entregas_unidades=reg.entregas_unidades,
            estoque_unidades=reg.estoque_unidades,
            estoque_vgv_mi=reg.estoque_vgv_mi,
            source_pdf_url=reg.source_pdf_url,
            source_pdf_hash=reg.source_pdf_hash,
            extracted_at=reg.extracted_at.isoformat() if reg.extracted_at else "",
        )


class CatalogoResponse(BaseModel):
    sha256: str
    url: str
    empresa: str
    descoberto_em: str
    processado_em: Optional[str]
    status: str
    erro_msg: Optional[str]


class IngestaoRequest(BaseModel):
    url: str
    empresa: str


class StatusResponse(BaseModel):
    status: str
    total_registros: int
    total_pdfs_processados: int
    empresas: list[str]


# ---------------------------------------------------------------------------
# Dependência — DataCatalog singleton
# ---------------------------------------------------------------------------

_catalog: Optional[DataCatalog] = None
_extractor: Optional[PDFExtractor] = None


def get_catalog() -> DataCatalog:
    if _catalog is None:
        raise RuntimeError("Catálogo não inicializado")
    return _catalog


def get_extractor() -> PDFExtractor:
    if _extractor is None:
        raise RuntimeError("Extrator não inicializado")
    return _extractor


# ---------------------------------------------------------------------------
# Aplicação FastAPI
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa recursos no startup."""
    global _catalog, _extractor
    db_path = os.getenv("DATABASE_PATH", "data/pipeline.db")
    _catalog = DataCatalog(db_path=db_path)
    _extractor = PDFExtractor()
    logger.info("API inicializada")
    yield
    logger.info("API encerrada")


app = FastAPI(
    title="Pipeline UDA — Setor Habitacional",
    description=(
        "API para consulta de dados operacionais de incorporadoras brasileiras, "
        "extraídos automaticamente de relatórios/prévias operacionais em PDF "
        "publicados nas Centrais de Resultados (RI) de cada empresa."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/conjuntura", response_model=list[RegistroResponse], tags=["Dados"])
def listar_conjuntura(
    empresa: Optional[str] = Query(None, description="Filtrar por empresa (ex: MRV, Direcional, Tenda)"),
    ano: Optional[int] = Query(None, ge=2010, le=2100, description="Filtrar por ano (ex: 2025)"),
    trimestre: Optional[int] = Query(None, ge=1, le=4, description="Filtrar por trimestre (1-4)"),
    catalog: DataCatalog = Depends(get_catalog),
):
    """
    Retorna dados operacionais filtráveis por empresa, ano e trimestre.

    Exemplos:
    - `/api/conjuntura?empresa=MRV&ano=2025&trimestre=3`
    - `/api/conjuntura?ano=2025`
    - `/api/conjuntura?empresa=Tenda`
    """
    registros = catalog.consultar(empresa=empresa, ano=ano, trimestre=trimestre)
    return [RegistroResponse.from_orm(r) for r in registros]


@app.get("/api/conjuntura/{registro_id}", response_model=RegistroResponse, tags=["Dados"])
def obter_registro(
    registro_id: int,
    catalog: DataCatalog = Depends(get_catalog),
):
    """Retorna um registro operacional específico pelo ID."""
    from sqlmodel import Session, select
    from .catalog import RegistroOperacional as Reg
    with Session(catalog.engine) as session:
        reg = session.get(Reg, registro_id)
    if not reg:
        raise HTTPException(status_code=404, detail="Registro não encontrado")
    return RegistroResponse.from_orm(reg)


@app.get("/api/catalogo", response_model=list[CatalogoResponse], tags=["Linhagem"])
def listar_catalogo(catalog: DataCatalog = Depends(get_catalog)):
    """
    Retorna o catálogo completo de PDFs processados com data lineage.
    Cada entrada associa um PDF à sua URL de origem e status de processamento.
    """
    entradas = catalog.listar_catalogo()
    return [
        CatalogoResponse(
            sha256=e.sha256,
            url=e.url,
            empresa=e.empresa,
            descoberto_em=e.descoberto_em.isoformat(),
            processado_em=e.processado_em.isoformat() if e.processado_em else None,
            status=e.status,
            erro_msg=e.erro_msg,
        )
        for e in entradas
    ]


@app.post("/api/ingestao/manual", tags=["Ingestão"])
async def ingestao_manual(
    req: IngestaoRequest,
    catalog: DataCatalog = Depends(get_catalog),
    extractor: PDFExtractor = Depends(get_extractor),
):
    """
    Dispara o processamento de um PDF diretamente por URL.
    Útil para testes e para adicionar PDFs que não foram detectados
    automaticamente pelo scraper.

    Exemplo de body:
    ```json
    {
      "url": "https://ri.mrv.com.br/previasoperacionais/3T25.pdf",
      "empresa": "MRV"
    }
    ```
    """
    # Deduplicação por URL
    hash_url = catalog.hash_url(req.url)
    if catalog.ja_processado(hash_url):
        return JSONResponse(
            status_code=200,
            content={"status": "ignorado", "motivo": "PDF já processado anteriormente"},
        )

    # Download
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.get(req.url)
            resp.raise_for_status()
            pdf_bytes = resp.content
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Falha ao baixar PDF: {e}")

    sha256 = catalog.hash_bytes(pdf_bytes)

    if catalog.ja_processado(sha256):
        return JSONResponse(
            status_code=200,
            content={"status": "ignorado", "motivo": "Conteúdo idêntico já processado"},
        )

    catalog.registrar_pdf(sha256, req.url, req.empresa)

    # Extração
    try:
        result = extractor.extrair(pdf_bytes, req.url, sha256)
    except Exception as e:
        catalog.marcar_erro(sha256, str(e))
        raise HTTPException(status_code=500, detail=f"Erro na extração: {e}")

    salvos = catalog.salvar_registros(result.registros)
    catalog.marcar_processado(sha256)

    return {
        "status": "processado",
        "sha256": sha256,
        "registros_extraidos": len(result.registros),
        "registros_salvos": salvos,
        "observacoes": result.observacoes,
    }


@app.get("/api/status", response_model=StatusResponse, tags=["Sistema"])
def status(catalog: DataCatalog = Depends(get_catalog)):
    """Retorna estatísticas do pipeline (health check)."""
    from sqlmodel import Session, select, func
    from .catalog import RegistroOperacional as Reg, PDFCatalog

    with Session(catalog.engine) as session:
        total_regs = session.exec(select(func.count()).select_from(Reg)).one()
        total_pdfs = session.exec(
            select(func.count()).select_from(PDFCatalog).where(PDFCatalog.status == "processado")
        ).one()
        empresas = session.exec(select(Reg.empresa).distinct()).all()

    return StatusResponse(
        status="ok",
        total_registros=total_regs,
        total_pdfs_processados=total_pdfs,
        empresas=sorted(set(empresas)),
    )
