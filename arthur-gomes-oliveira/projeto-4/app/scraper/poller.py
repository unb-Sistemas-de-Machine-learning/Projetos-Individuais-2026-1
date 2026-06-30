import logging
import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from sqlalchemy.orm import Session

from app.scraper.sources import FonteRI, FONTES
from app.database.session import SessionLocal
from app.database import crud
from app.database.crud import status_extracao
from app.pipeline.contracts import ErroExtracao
from app.pipeline.pdf_parser import extrair_paginas_de_bytes
from app.pipeline.llm_extractor import extrair_dados
from app.pipeline.deduplicator import calcular_hash, ja_processado, registrar_no_catalogo

logger = logging.getLogger(__name__)


def varrer_fonte(fonte: FonteRI, db: Session) -> int:
    """Varre o portal de RI de uma construtora e processa os PDFs novos. Retorna a quantidade processada."""
    logger.info("Varrendo fonte: %s — %s", fonte.empresa, fonte.url_resultados)
    try:
        response = httpx.get(fonte.url_resultados, follow_redirects=True, timeout=20)
        response.raise_for_status()
    except httpx.HTTPError as e:
        logger.error("Erro ao acessar portal de RI de %s: %s", fonte.empresa, e)
        return 0

    soup = BeautifulSoup(response.text, "html.parser")
    links_pdf = _extrair_links_pdf(soup, fonte)

    processados = 0
    for url_pdf in links_pdf:
        processados += _processar_pdf(url_pdf, fonte.empresa, db)

    return processados


def _extrair_links_pdf(soup: BeautifulSoup, fonte: FonteRI) -> list[str]:
    links = []
    for tag in soup.select(fonte.seletor_links):
        href = tag.get("href", "")
        texto = tag.get_text(strip=True).lower()
        if any(kw in href.lower() or kw in texto for kw in fonte.palavras_chave):
            url_completa = urljoin(fonte.url_resultados, href)
            links.append(url_completa)
    return links


def _processar_pdf(url: str, empresa: str, db: Session) -> int:
    try:
        response = httpx.get(url, follow_redirects=True, timeout=30)
        response.raise_for_status()
        pdf_bytes = response.content
    except httpx.HTTPError as e:
        logger.error("Erro ao baixar PDF %s: %s", url, e)
        return 0

    hash_doc = calcular_hash(pdf_bytes)

    if ja_processado(hash_doc, db):
        logger.info("PDF já processado (hash=%s), ignorando.", hash_doc)
        return 0

    paginas = extrair_paginas_de_bytes(pdf_bytes)
    if not paginas:
        registrar_no_catalogo(db, hash_doc, url, empresa, status="erro_validacao", erro_detalhe="Nenhuma página com dados.")
        return 0

    resultado = extrair_dados(paginas, fonte_url=url, hash_documento=hash_doc)

    if isinstance(resultado, ErroExtracao):
        registrar_no_catalogo(db, hash_doc, url, empresa, status="erro_validacao", erro_detalhe=resultado.json_bruto)
        logger.warning("Contrato rejeitou dados de %s: %s", url, resultado.motivo)
        return 0

    crud.salvar_dado_operacional(db, resultado)
    registrar_no_catalogo(db, hash_doc, url, empresa, status=status_extracao(resultado))
    logger.info("Processado: %s %sT%s — %s", resultado.empresa, resultado.trimestre, resultado.ano, url)
    return 1


def varrer_todas_fontes():
    """Entry point chamado pelo scheduler."""
    db = SessionLocal()
    try:
        total = 0
        for fonte in FONTES:
            total += varrer_fonte(fonte, db)
        logger.info("Ciclo de varredura concluído. PDFs novos processados: %d", total)
    finally:
        db.close()
