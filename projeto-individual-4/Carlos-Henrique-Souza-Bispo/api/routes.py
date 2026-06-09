from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from catalog.catalog_db import (
    catalog_summary,
    get_pdf_by_hash,
    get_session,
    is_hash_known,
    list_empresas,
    list_periodos,
    query_conjuntura,
)
from catalog.models import PdfCatalog
from processing.validator import normalize_company_name
from scraper.companies import COMPANIES, Company
from scraper.ri_scraper import PDF_CACHE_DIR, discover_company_pdf_urls, scrape_company

from .schemas import ConjunturaResponse, EmpresaResponse, PdfStatusResponse

router = APIRouter()


def _safe_sum(values):
    filtered = [value for value in values if value is not None]
    return sum(filtered) if filtered else None


def _company_key(value: str) -> str:
    return value.lower().replace(" ", "").replace("&", "").replace(".", "")


def _select_companies(name: str | None) -> list[Company]:
    if not name:
        return COMPANIES

    wanted = _company_key(name)
    selected = [company for company in COMPANIES if _company_key(company.name) == wanted]
    if not selected:
        known = ", ".join(company.name for company in COMPANIES)
        raise HTTPException(status_code=404, detail=f"Empresa nao configurada: {name}. Opcoes: {known}")
    return selected


def _pdf_file_for_hash(pdf_hash: str) -> Path | None:
    prefix = pdf_hash[:12]
    matches = sorted(PDF_CACHE_DIR.glob(f"*_{prefix}.pdf"))
    return matches[0] if matches else None


def _safe_pdf_path(filename: str) -> Path:
    path = (PDF_CACHE_DIR / filename).resolve()
    root = PDF_CACHE_DIR.resolve()
    if not path.is_file() or root not in path.parents:
        raise HTTPException(status_code=404, detail="PDF nao encontrado no cache local")
    return path


@router.get(
    "/conjuntura",
    response_model=ConjunturaResponse,
    summary="Dados operacionais das incorporadoras",
)
def get_conjuntura(
    empresa: str | None = Query(default=None, description="Empresa: MRV, Cury, Tenda, Plano&Plano, Direcional ou Pacaembu"),
    ano: int | None = Query(default=None, ge=2020, le=2030),
    trimestre: int | None = Query(default=None, ge=1, le=4),
    incluir_linhagem: bool = Query(default=False),
) -> ConjunturaResponse:
    empresa_normalizada = normalize_company_name(empresa) if empresa else None
    dados_db = query_conjuntura(empresa=empresa_normalizada, ano=ano, trimestre=trimestre)

    dados = [
        EmpresaResponse(
            empresa=item.empresa,
            ano=item.ano,
            trimestre=f"{item.trimestre}T{item.ano}",
            lancamentos_unidades=item.lancamentos_unidades,
            lancamentos_vgv_milhoes=item.lancamentos_vgv_milhoes,
            vendas_unidades=item.vendas_unidades,
            vendas_vgv_milhoes=item.vendas_vgv_milhoes,
            vso_percentual=item.vso_percentual,
            estoque_unidades=item.estoque_unidades,
            fonte_pdf_url=item.fonte_pdf_url if incluir_linhagem else None,
            fonte_pdf_hash=item.fonte_pdf_hash if incluir_linhagem else None,
            data_extracao=item.data_extracao,
        )
        for item in dados_db
    ]

    return ConjunturaResponse(
        total=len(dados),
        filtros_aplicados={"empresa": empresa_normalizada, "ano": ano, "trimestre": trimestre},
        dados=dados,
        total_lancamentos_unidades=_safe_sum(item.lancamentos_unidades for item in dados_db),
        total_vendas_unidades=_safe_sum(item.vendas_unidades for item in dados_db),
        total_lancamentos_vgv_milhoes=_safe_sum(item.lancamentos_vgv_milhoes for item in dados_db),
        total_vendas_vgv_milhoes=_safe_sum(item.vendas_vgv_milhoes for item in dados_db),
    )


@router.get("/conjuntura/empresas", summary="Lista empresas disponiveis")
def get_empresas():
    empresas = list_empresas()
    return {"empresas": empresas, "total": len(empresas)}


@router.get("/conjuntura/periodos", summary="Lista periodos disponiveis")
def get_periodos():
    return {"periodos": list_periodos()}


@router.get(
    "/pipeline/status",
    response_model=list[PdfStatusResponse],
    summary="Status do pipeline de ingestao",
)
def get_pipeline_status(limit: int = Query(default=20, ge=1, le=100)) -> list[PdfStatusResponse]:
    with get_session() as session:
        pdfs = session.query(PdfCatalog).order_by(PdfCatalog.data_deteccao.desc()).limit(limit).all()
        return [
            PdfStatusResponse(
                empresa=pdf.empresa or "desconhecida",
                pdf_url=pdf.pdf_url,
                pdf_hash=pdf.pdf_hash[:12] + "...",
                sucesso=pdf.sucesso,
                erro=pdf.erro_mensagem,
                data_processamento=pdf.data_processamento,
            )
            for pdf in pdfs
        ]


@router.get("/pipeline/resumo", summary="Resumo do catalogo de dados")
def get_pipeline_resumo():
    return catalog_summary()


@router.get("/scraping/empresas", summary="Empresas configuradas para scraping")
def get_scraping_empresas():
    return {
        "empresas": [
            {
                "nome": company.name,
                "portal_ri": company.ri_url,
                "base_url": company.base_url,
            }
            for company in COMPANIES
        ]
    }


@router.post("/scraping/descobrir", summary="Descobre PDFs candidatos nos portais RI")
def post_scraping_descobrir(
    empresa: str | None = Query(default=None),
    max_links: int = Query(default=3, ge=1, le=10),
):
    resultados = []
    for company in _select_companies(empresa):
        urls = discover_company_pdf_urls(company, max_links=max_links)
        resultados.append(
            {
                "empresa": company.name,
                "portal_ri": company.ri_url,
                "total": len(urls),
                "urls": urls,
            }
        )
    return {"processou": False, "max_links": max_links, "resultados": resultados}


@router.post("/scraping/processar", summary="Baixa e processa PDFs candidatos")
def post_scraping_processar(
    empresa: str | None = Query(default=None),
    max_links: int = Query(default=1, ge=1, le=5),
    force: bool = Query(default=False),
):
    from main import run_pipeline

    resultados = []
    total_processados = 0
    total_baixados = 0
    total_pulados = 0
    total_erros = 0

    for company in _select_companies(empresa):
        company_result = {
            "empresa": company.name,
            "portal_ri": company.ri_url,
            "pdfs": [],
        }

        pdfs = scrape_company(company, max_pdfs=max_links)
        total_baixados += len(pdfs)

        for pdf_data in pdfs:
            item = {
                "url": pdf_data["url"],
                "hash": pdf_data["hash"],
                "status": "pendente",
                "mensagem": None,
            }

            try:
                if is_hash_known(pdf_data["hash"]) and not force:
                    item["status"] = "pulado"
                    item["mensagem"] = "PDF ja processado com sucesso"
                    total_pulados += 1
                else:
                    run_pipeline(pdf_data)
                    cached = _pdf_file_for_hash(pdf_data["hash"])
                    item["status"] = "processado"
                    item["cache_url"] = f"/api/pdfs/by-hash/{pdf_data['hash']}"
                    item["arquivo_local"] = str(cached) if cached else None
                    total_processados += 1
            except Exception as exc:
                item["status"] = "erro"
                item["mensagem"] = str(exc)
                total_erros += 1

            company_result["pdfs"].append(item)

        resultados.append(company_result)

    return {
        "processou": True,
        "force": force,
        "max_links": max_links,
        "total_baixados": total_baixados,
        "total_processados": total_processados,
        "total_pulados": total_pulados,
        "total_erros": total_erros,
        "cache_dir": str(PDF_CACHE_DIR),
        "resultados": resultados,
    }


@router.get("/pdfs", summary="Lista PDFs salvos no cache local")
def get_cached_pdfs():
    files = []
    for path in sorted(PDF_CACHE_DIR.glob("*.pdf"), key=lambda item: item.stat().st_mtime, reverse=True):
        hash_prefix = path.stem.rsplit("_", 1)[-1]
        catalog = None
        with get_session() as session:
            catalog = (
                session.query(PdfCatalog)
                .filter(PdfCatalog.pdf_hash.like(f"{hash_prefix}%"))
                .order_by(PdfCatalog.data_deteccao.desc())
                .first()
            )

        files.append(
            {
                "arquivo": path.name,
                "tamanho_bytes": path.stat().st_size,
                "modificado_em": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                "empresa": catalog.empresa if catalog else path.stem.rsplit("_", 1)[0],
                "pdf_hash": catalog.pdf_hash if catalog else hash_prefix,
                "pdf_url": catalog.pdf_url if catalog else None,
                "cache_url": f"/api/pdfs/files/{path.name}",
            }
        )

    return {"cache_dir": str(PDF_CACHE_DIR), "total": len(files), "pdfs": files}


@router.get("/pdfs/by-hash/{pdf_hash}", summary="Abre PDF salvo pelo hash")
def get_pdf_by_hash_file(pdf_hash: str):
    path = _pdf_file_for_hash(pdf_hash)
    if not path:
        catalog = get_pdf_by_hash(pdf_hash)
        if catalog:
            raise HTTPException(status_code=404, detail="PDF esta no catalogo, mas nao foi encontrado em data/pdfs")
        raise HTTPException(status_code=404, detail="PDF nao encontrado")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/pdfs/files/{filename}", summary="Abre PDF salvo pelo nome do arquivo")
def get_pdf_file(filename: str):
    path = _safe_pdf_path(filename)
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/health", summary="Health check")
def health_check():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat(), "version": "1.0.0"}
