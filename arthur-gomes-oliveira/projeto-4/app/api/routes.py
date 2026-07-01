import httpx
import logging
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.database import crud
from app.pipeline.contracts import ErroExtracao
from app.pipeline.pdf_parser import extrair_paginas_de_bytes
from app.pipeline.llm_extractor import extrair_dados
from app.pipeline.deduplicator import calcular_hash, ja_processado, registrar_no_catalogo

router = APIRouter()
logger = logging.getLogger(__name__)


# ── GET /api/conjuntura ────────────────────────────────────────────────────────

@router.get("/conjuntura")
def listar_conjuntura(
    empresa: str | None = Query(None),
    ano: int | None = Query(None),
    trimestre: str | None = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    total, registros = crud.consultar_dados(db, empresa, ano, trimestre, page, limit)
    return {
        "total": total,
        "page": page,
        "dados": [_serializar(r) for r in registros],
    }


# ── GET /api/conjuntura/{id} ───────────────────────────────────────────────────

@router.get("/conjuntura/{id}")
def detalhar_conjuntura(id: int, db: Session = Depends(get_db)):
    registro = crud.buscar_dado_por_id(db, id)
    if not registro:
        raise HTTPException(status_code=404, detail="Registro não encontrado.")
    return _serializar(registro)


# ── GET /api/catalogo ─────────────────────────────────────────────────────────

@router.get("/catalogo")
def listar_catalogo(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    total, registros = crud.listar_catalogo(db, page, limit)
    return {
        "total": total,
        "page": page,
        "documentos": [
            {
                "id": r.id,
                "empresa": r.empresa,
                "url": r.url,
                "hash_documento": r.hash_documento,
                "status": r.status,
                "data_processamento": r.data_processamento.isoformat(),
                "erro_detalhe": r.erro_detalhe,
            }
            for r in registros
        ],
    }


# ── POST /api/processar ───────────────────────────────────────────────────────

class ProcessarRequest(BaseModel):
    url: str
    empresa: str


@router.post("/processar", status_code=202)
def processar_pdf(req: ProcessarRequest, db: Session = Depends(get_db)):
    try:
        response = httpx.get(req.url, follow_redirects=True, timeout=60)
        response.raise_for_status()
        pdf_bytes = response.content
    except httpx.HTTPError as e:
        raise HTTPException(status_code=400, detail=f"Erro ao baixar PDF: {e}")

    hash_doc = calcular_hash(pdf_bytes)

    if ja_processado(hash_doc, db):
        return {"status": "duplicado", "hash_documento": hash_doc}

    paginas = extrair_paginas_de_bytes(pdf_bytes)
    if not paginas:
        registrar_no_catalogo(db, hash_doc, req.url, req.empresa, status="erro_validacao", erro_detalhe="Nenhuma página com dados encontrada.")
        raise HTTPException(status_code=422, detail="PDF sem páginas com dados numéricos.")

    resultado = extrair_dados(paginas, fonte_url=req.url, hash_documento=hash_doc)

    if isinstance(resultado, ErroExtracao):
        registrar_no_catalogo(db, hash_doc, req.url, req.empresa, status="erro_validacao", erro_detalhe=resultado.json_bruto)
        raise HTTPException(status_code=422, detail=f"Contrato semântico rejeitou os dados: {resultado.motivo}")

    crud.salvar_dado_operacional(db, resultado)
    registrar_no_catalogo(db, hash_doc, req.url, req.empresa, status=crud.status_extracao(resultado))

    return {"status": "processado", "hash_documento": hash_doc, "empresa": resultado.empresa, "ano": resultado.ano, "trimestre": resultado.trimestre}


# ── POST /api/processar-arquivo ──────────────────────────────────────────────

@router.post("/processar-arquivo", status_code=202)
def processar_arquivo(
    empresa: str = Form(...),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    pdf_bytes = arquivo.file.read()
    hash_doc = calcular_hash(pdf_bytes)

    if ja_processado(hash_doc, db):
        return {"status": "duplicado", "hash_documento": hash_doc}

    paginas = extrair_paginas_de_bytes(pdf_bytes)
    if not paginas:
        registrar_no_catalogo(db, hash_doc, arquivo.filename, empresa, status="erro_validacao", erro_detalhe="Nenhuma página com dados encontrada.")
        raise HTTPException(status_code=422, detail="PDF sem páginas com dados numéricos.")

    resultado = extrair_dados(paginas, fonte_url=arquivo.filename, hash_documento=hash_doc)

    if isinstance(resultado, ErroExtracao):
        registrar_no_catalogo(db, hash_doc, arquivo.filename, empresa, status="erro_validacao", erro_detalhe=resultado.json_bruto)
        raise HTTPException(status_code=422, detail=f"Contrato semântico rejeitou os dados: {resultado.motivo}")

    crud.salvar_dado_operacional(db, resultado)
    registrar_no_catalogo(db, hash_doc, arquivo.filename, empresa, status=crud.status_extracao(resultado))

    return {"status": "processado", "hash_documento": hash_doc, "empresa": resultado.empresa, "ano": resultado.ano, "trimestre": resultado.trimestre}


# ── helpers ───────────────────────────────────────────────────────────────────

def _serializar(r):
    return {
        "id": r.id,
        "empresa": r.empresa,
        "ano": r.ano,
        "trimestre": r.trimestre,
        "vendas_contratadas": r.vendas_contratadas,
        "unidades_vendidas": r.unidades_vendidas,
        "vso": r.vso,
        "lancamentos_valor": r.lancamentos_valor,
        "unidades_lancadas": r.unidades_lancadas,
        "estoque_valor": r.estoque_valor,
        "unidades_estoque": r.unidades_estoque,
        "fonte_url": r.fonte_url,
        "hash_documento": r.hash_documento,
        "data_coleta": r.data_coleta.isoformat(),
    }
