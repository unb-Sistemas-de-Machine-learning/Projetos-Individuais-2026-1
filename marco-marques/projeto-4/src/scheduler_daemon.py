"""Daemon de polling: varre portais de RI diariamente e processa novos PDFs."""

import hashlib
import logging
import os
from pathlib import Path

import anthropic
import requests
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from catalog import Catalogo
from crawler import EMPRESAS, ConfigEmpresa, inferir_periodo
from extractor import processar_pdf

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

DIR_PDFS = Path(os.getenv("PDF_DIR", "data/pdfs"))
DIR_PDFS.mkdir(parents=True, exist_ok=True)
catalogo = Catalogo(os.getenv("DB_PATH", "data/catalog.db"))

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; BoletimBot/1.0)"}


def varrer_empresa(empresa: ConfigEmpresa, cliente: anthropic.Anthropic) -> None:
    from crawler import encontrar_links_pdf

    links = encontrar_links_pdf(empresa)
    logger.info(f"[{empresa.nome}] {len(links)} link(s) encontrado(s)")

    for url in links:
        try:
            _processar_link(url, empresa.nome, cliente)
        except Exception as exc:
            logger.error(f"[{empresa.nome}] Erro em {url}: {exc}", exc_info=True)


def _processar_link(url: str, nome_empresa: str, cliente: anthropic.Anthropic) -> None:
    # Baixa o conteúdo para calcular o hash ANTES de salvar (idempotência)
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=30)
        resp.raise_for_status()
        conteudo = resp.content
    except Exception as exc:
        logger.warning(f"Não foi possível baixar {url}: {exc}")
        return

    hash_doc = hashlib.sha256(conteudo).hexdigest()

    if catalogo.ja_processado(hash_doc):
        logger.info(f"  Já processado ({hash_doc[:8]}…). Ignorando.")
        return

    from urllib.parse import urlparse

    nome_arquivo = Path(urlparse(url).path).name or f"doc_{hash_doc[:8]}.pdf"
    if not nome_arquivo.endswith(".pdf"):
        nome_arquivo += ".pdf"

    caminho = DIR_PDFS / nome_arquivo
    caminho.write_bytes(conteudo)

    trimestre, ano = inferir_periodo(nome_arquivo)
    catalogo.registrar_documento(hash_doc, url, nome_arquivo, nome_empresa, ano, trimestre)

    try:
        resultado = processar_pdf(caminho, nome_empresa, ano, trimestre, url, cliente)
        catalogo.salvar_metricas(resultado)
        logger.info(f"  Processado: {nome_empresa} {trimestre}/{ano}")
    except Exception as exc:
        catalogo.marcar_erro(hash_doc, str(exc))
        logger.error(f"  Falha no processamento: {exc}")


def varrer_todas() -> None:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        logger.error("ANTHROPIC_API_KEY não configurada. Pulando varredura.")
        return

    cliente = anthropic.Anthropic(api_key=api_key)
    for empresa in EMPRESAS:
        varrer_empresa(empresa, cliente)


if __name__ == "__main__":
    varrer_todas()  # Executa imediatamente ao iniciar

    scheduler = BlockingScheduler(timezone="America/Sao_Paulo")
    scheduler.add_job(
        varrer_todas,
        trigger=CronTrigger(hour=8, minute=0),
        id="varredura_diaria",
        name="Varredura diária dos portais de RI",
        replace_existing=True,
    )
    logger.info("Scheduler iniciado — varredura diária às 08:00 (Horário de Brasília).")
    try:
        scheduler.start()
    except KeyboardInterrupt:
        logger.info("Scheduler encerrado.")
