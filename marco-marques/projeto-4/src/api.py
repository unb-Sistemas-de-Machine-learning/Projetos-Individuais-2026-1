"""API REST para consulta do banco de métricas habitacionais."""

import logging
import os
from pathlib import Path
from typing import Optional

import anthropic
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from catalog import Catalogo
from crawler import inferir_periodo
from extractor import calcular_hash_arquivo, processar_pdf

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Pipeline UDA — Setor Habitacional",
    description="Métricas operacionais de incorporadoras brasileiras extraídas por IA",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_DB_PATH = os.getenv("DB_PATH", "data/catalog.db")
_PDF_DIR = Path(os.getenv("PDF_DIR", "data/pdfs"))
_PDF_DIR.mkdir(parents=True, exist_ok=True)

catalogo = Catalogo(_DB_PATH)


def _anthropic_client() -> anthropic.Anthropic:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY não configurada")
    return anthropic.Anthropic(api_key=api_key)


# ---------------------------------------------------------------------------
# Endpoints de consulta
# ---------------------------------------------------------------------------


@app.get("/api/health", tags=["sistema"])
def health():
    return {"status": "ok", "versao": "1.0.0"}


@app.get("/api/empresas", tags=["consulta"])
def listar_empresas():
    return {"empresas": catalogo.listar_empresas()}


@app.get("/api/conjuntura", tags=["consulta"])
def consultar_conjuntura(
    empresa: Optional[str] = Query(None, description="Nome da empresa (ex: MRV)"),
    ano: Optional[int] = Query(None, description="Ano de referência (ex: 2025)"),
    trimestre: Optional[int] = Query(None, description="Número do trimestre: 1, 2, 3 ou 4"),
):
    """Retorna métricas operacionais filtrando por empresa e/ou período."""
    tri_str = f"{trimestre}T" if trimestre else None
    dados = catalogo.consultar_metricas(empresa=empresa, ano=ano, trimestre=tri_str)
    return {"total": len(dados), "dados": dados}


@app.get("/api/catalogo/documentos", tags=["linhagem"])
def listar_documentos():
    """Retorna o catálogo completo com linhagem de todos os documentos ingeridos."""
    return {"documentos": catalogo.listar_documentos()}


# ---------------------------------------------------------------------------
# Endpoints de ingestão
# ---------------------------------------------------------------------------


class PedidoURL(BaseModel):
    url_pdf: str
    empresa: str
    ano: Optional[int] = None
    trimestre: Optional[str] = None  # "1T" … "4T"


@app.post("/api/pipeline/processar", tags=["ingestão"])
async def processar_por_url(pedido: PedidoURL, background_tasks: BackgroundTasks):
    """Baixa um PDF a partir de uma URL e dispara o processamento em background."""
    background_tasks.add_task(_pipeline_url, pedido)
    return {"mensagem": "Processamento iniciado", "url": pedido.url_pdf}


def _pipeline_url(pedido: PedidoURL) -> None:
    from crawler import baixar_pdf

    try:
        cliente = _anthropic_client()
    except HTTPException as exc:
        logger.error(exc.detail)
        return

    caminho = baixar_pdf(pedido.url_pdf, _PDF_DIR)
    if not caminho:
        return

    hash_doc = calcular_hash_arquivo(caminho)
    if catalogo.ja_processado(hash_doc):
        logger.info(f"Documento já processado ({hash_doc[:8]}…). Ignorando.")
        caminho.unlink(missing_ok=True)
        return

    ano = pedido.ano
    trimestre = pedido.trimestre
    if not ano or not trimestre:
        tri_inf, ano_inf = inferir_periodo(caminho.name)
        ano = ano or ano_inf
        trimestre = trimestre or tri_inf

    catalogo.registrar_documento(hash_doc, pedido.url_pdf, caminho.name, pedido.empresa, ano, trimestre)
    try:
        resultado = processar_pdf(caminho, pedido.empresa, ano, trimestre, pedido.url_pdf, cliente)
        catalogo.salvar_metricas(resultado)
    except Exception as exc:
        catalogo.marcar_erro(hash_doc, str(exc))
        logger.error(f"Falha no processamento: {exc}", exc_info=True)


class PedidoArquivoLocal(BaseModel):
    caminho_pdf: str
    empresa: str
    ano: int
    trimestre: str
    url_fonte: str = "arquivo-local"


@app.post("/api/pipeline/processar-local", tags=["ingestão"])
def processar_arquivo_local(pedido: PedidoArquivoLocal):
    """Processa um PDF já presente no sistema de arquivos (útil para testes)."""
    path = Path(pedido.caminho_pdf)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Arquivo não encontrado: {pedido.caminho_pdf}")

    cliente = _anthropic_client()
    hash_doc = calcular_hash_arquivo(path)

    if catalogo.ja_processado(hash_doc):
        return {"mensagem": "Documento já processado", "hash": hash_doc}

    catalogo.registrar_documento(
        hash_doc, pedido.url_fonte, path.name, pedido.empresa, pedido.ano, pedido.trimestre
    )
    try:
        resultado = processar_pdf(
            path, pedido.empresa, pedido.ano, pedido.trimestre, pedido.url_fonte, cliente
        )
        catalogo.salvar_metricas(resultado)
        return {"mensagem": "Processado com sucesso", "dados": resultado.model_dump()}
    except Exception as exc:
        catalogo.marcar_erro(hash_doc, str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
