"""
Pipeline: orquestra o ETL completo para cada documento.

Fluxo:
  1. SHA-256 da URL -> deduplicacao rapida
  2. Download -> SHA-256 do conteudo
  3. Parsear -> Chunkar
  4. Unica chamada LLM (triagem + extracao unificadas)
     None -> remove arquivo e para
  5. Upsert MetricaOperacional
  6. Linhagem
"""
import logging
import time

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.database.models import Documento, MetricaOperacional
from app.database.session import get_session
from app.ingestion.downloader import download_pdf
from app.ingestion.scraper import PDFLink, discover_all
from app.lineage.lineage import registrar_linhagem
from app.processing.chunker import chunk_pages
from app.processing.extractor import extrair_metricas
from app.processing.pdf_parser import parse_pdf
from app.utils.hashing import hash_bytes, hash_url

logger = logging.getLogger(__name__)


def _doc_exists(session, sha256: str) -> bool:
    return session.query(Documento).filter(Documento.sha256 == sha256).first() is not None


def _upsert_metrica(session, documento_id: int, m) -> None:
    stmt = pg_insert(MetricaOperacional).values(
        documento_id=documento_id,
        empresa=m.empresa, ano=m.ano, trimestre=m.trimestre,
        lancamentos_unidades=m.lancamentos_unidades,
        lancamentos_vgv_mi=m.lancamentos_vgv_mi,
        vendas_unidades=m.vendas_unidades,
        vendas_vgv_mi=m.vendas_vgv_mi,
        entregas_unidades=m.entregas_unidades,
        estoque_unidades=m.estoque_unidades,
        estoque_vgv_mi=m.estoque_vgv_mi,
        vso=m.vso,
    ).on_conflict_do_update(
        constraint="uq_metrica_periodo",
        set_=dict(
            documento_id=documento_id,
            lancamentos_unidades=m.lancamentos_unidades,
            lancamentos_vgv_mi=m.lancamentos_vgv_mi,
            vendas_unidades=m.vendas_unidades,
            vendas_vgv_mi=m.vendas_vgv_mi,
            entregas_unidades=m.entregas_unidades,
            estoque_unidades=m.estoque_unidades,
            estoque_vgv_mi=m.estoque_vgv_mi,
            vso=m.vso,
        ),
    )
    session.execute(stmt)


def processar_pdf(link: PDFLink) -> None:
    session = get_session()
    try:
        if _doc_exists(session, hash_url(link.url)):
            logger.info("[%s] Ja processado (URL).", link.empresa)
            return
        caminho, conteudo = download_pdf(link.url)
        if caminho is None:
            return
        sha = hash_bytes(conteudo)
        if _doc_exists(session, sha):
            logger.info("[%s] Conteudo identico ja processado.", link.empresa)
            caminho.unlink(missing_ok=True)
            return
        paginas = parse_pdf(caminho)
        if not paginas:
            caminho.unlink(missing_ok=True)
            return
        chunks = chunk_pages(paginas)
        metricas = extrair_metricas(
            chunks=chunks, empresa=link.empresa,
            source_pdf_url=link.url, source_pdf_hash=sha,
        )
        if metricas is None:
            caminho.unlink(missing_ok=True)
            return
        doc = Documento(empresa=link.empresa, source_url=link.url,
                        sha256=sha, caminho_local=str(caminho))
        session.add(doc)
        session.flush()
        _upsert_metrica(session, doc.id, metricas)
        registrar_linhagem(session=session, documento_id=doc.id,
                           source_pdf_url=metricas.source_pdf_url,
                           source_pdf_hash=metricas.source_pdf_hash,
                           pagina_origem=metricas.pagina_origem)
        session.commit()
        logger.info("[%s] Salvo -- T%s/%s | lanc=%s | vendas=%s | estoque=%s | vso=%s",
                    metricas.empresa, metricas.trimestre, metricas.ano,
                    metricas.lancamentos_vgv_mi, metricas.vendas_vgv_mi,
                    metricas.estoque_vgv_mi, metricas.vso)
    except Exception as exc:
        session.rollback()
        logger.error("[%s] Erro: %s", link.empresa, exc)
    finally:
        session.close()


def executar_pipeline() -> None:
    logger.info("=== Inicio do pipeline ===")
    links = discover_all()
    logger.info("Candidatos: %d", len(links))
    for link in links:
        processar_pdf(link)
        time.sleep(2)
    logger.info("=== Pipeline concluido ===")