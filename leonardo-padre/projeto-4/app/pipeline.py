"""
Pipeline: orquestra o ETL completo para cada documento encontrado.

Fluxo por PDF:
  1. SHA-256 da URL -> se ja existe no BD, ignora
  2. Download -> SHA-256 do conteudo (idempotencia real)
  3. Parsear -> Chunkar
  4. Triagem rapida via LLM (so o primeiro chunk, ~200 tokens)
     -> Se nao for previa operacional: remove arquivo do disco e abandona
  5. Extrair metricas completas via LLM
  6. Persistir Documento + MetricaOperacional + Linhagem
"""
import logging
import time

from app.database.models import Documento, MetricaOperacional
from app.database.session import get_session
from app.ingestion.downloader import download_pdf
from app.ingestion.scraper import PDFLink, discover_all
from app.lineage.lineage import registrar_linhagem
from app.processing.chunker import chunk_pages
from app.processing.extractor import extrair_metricas, triagem_rapida
from app.processing.pdf_parser import parse_pdf
from app.utils.hashing import hash_bytes, hash_url

logger = logging.getLogger(__name__)


def _exists(session, sha256: str) -> bool:
    return session.query(Documento).filter(Documento.sha256 == sha256).first() is not None


def processar_pdf(link: PDFLink) -> None:
    sha_url = hash_url(link.url)
    session = get_session()

    try:
        # 1. Deduplicacao por URL
        if _exists(session, sha_url):
            logger.info("[%s] Ja processado (URL): %s", link.empresa, link.url)
            return

        # 2. Download
        caminho, conteudo = download_pdf(link.url)
        if caminho is None:
            return

        # 3. Deduplicacao por conteudo
        sha_conteudo = hash_bytes(conteudo)
        if _exists(session, sha_conteudo):
            logger.info("[%s] Ja processado (conteudo identico): %s", link.empresa, sha_conteudo[:12])
            caminho.unlink(missing_ok=True)
            return

        # 4. Parsear -> Chunkar
        paginas = parse_pdf(caminho)
        if not paginas:
            logger.warning("[%s] Nenhuma pagina extraida de %s", link.empresa, link.url)
            caminho.unlink(missing_ok=True)
            return

        chunks = chunk_pages(paginas)

        # 5. Triagem rapida — descarta irrelevantes antes de gastar tokens
        if not triagem_rapida(chunks, link.empresa):
            logger.info("[%s] Documento descartado pela triagem — removendo arquivo.", link.empresa)
            caminho.unlink(missing_ok=True)
            return

        # 6. Persistir documento (so apos triagem aprovada)
        doc = Documento(
            empresa=link.empresa,
            source_url=link.url,
            sha256=sha_conteudo,
            caminho_local=str(caminho),
        )
        session.add(doc)
        session.flush()

        # 7. Extrair metricas completas
        metricas = extrair_metricas(
            chunks=chunks,
            empresa=link.empresa,
            source_pdf_url=link.url,
            source_pdf_hash=sha_conteudo,
        )
        if metricas is None:
            logger.warning("[%s] Extracao retornou None para %s", link.empresa, link.url)
            session.rollback()
            caminho.unlink(missing_ok=True)
            return

        # 8. Persistir metricas
        session.add(MetricaOperacional(
            documento_id=doc.id,
            empresa=metricas.empresa,
            ano=metricas.ano,
            trimestre=metricas.trimestre,
            lancamentos_unidades=metricas.lancamentos_unidades,
            lancamentos_vgv_mi=metricas.lancamentos_vgv_mi,
            vendas_unidades=metricas.vendas_unidades,
            vendas_vgv_mi=metricas.vendas_vgv_mi,
            entregas_unidades=metricas.entregas_unidades,
            estoque_unidades=metricas.estoque_unidades,
            estoque_vgv_mi=metricas.estoque_vgv_mi,
            vso=metricas.vso,
        ))

        # 9. Linhagem
        registrar_linhagem(
            session=session,
            documento_id=doc.id,
            source_pdf_url=metricas.source_pdf_url,
            source_pdf_hash=metricas.source_pdf_hash,
            pagina_origem=metricas.pagina_origem,
        )

        session.commit()
        logger.info(
            "[%s] Salvo — T%s/%s | lancamentos: %s mi | vendas: %s mi",
            metricas.empresa, metricas.trimestre, metricas.ano,
            metricas.lancamentos_vgv_mi, metricas.vendas_vgv_mi,
        )

    except Exception as exc:
        session.rollback()
        logger.error("[%s] Erro no pipeline para %s: %s", link.empresa, link.url, exc)
    finally:
        session.close()


def executar_pipeline() -> None:
    logger.info("=== Inicio da execucao do pipeline ===")
    links = discover_all()
    logger.info("Total de candidatos encontrados: %d", len(links))
    for link in links:
        processar_pdf(link)
        time.sleep(2)
    logger.info("=== Pipeline concluido ===")