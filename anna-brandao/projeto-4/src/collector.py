"""
collector.py — Coletor Automatizado de PDFs das Centrais de Resultados
=======================================================================
Estratégia de Ingestão: Polling com CronJob (APScheduler)
----------------------------------------------------------
O pipeline não executa manualmente — ele roda em background e verifica
os portais de RI das incorporadoras em intervalos configuráveis (padrão: 24h).

Por que Polling e não Webhooks/RSS?
- Os portais de RI brasileiros não expõem RSS feeds padronizados.
- Webhooks exigiriam integração ativa das empresas (inviável).
- Polling diário é respeitoso com os servidores (sem sobrecarga) e
  suficiente para o ciclo trimestral de publicação.

Idempotência:
- Antes de baixar qualquer PDF, o coletor calcula o SHA-256 da URL.
- Se o hash já estiver no catálogo como "processado", o arquivo é ignorado.
- Após o download, o SHA-256 do conteúdo é recalculado (mais robusto).

Arquitetura dos Scrapers:
- Cada incorporadora tem um scraper próprio (classe RIScraper) com seu
  método `descobrir_pdfs()` que retorna lista de (url, empresa).
- Adicionar novas empresas = adicionar uma subclasse sem tocar no pipeline.
"""

import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from bs4 import BeautifulSoup
from loguru import logger

from .catalog import DataCatalog
from .extractor import PDFExtractor


# ---------------------------------------------------------------------------
# Estrutura de dado para PDFs descobertos
# ---------------------------------------------------------------------------

@dataclass
class PDFLink:
    url: str
    empresa: str
    descricao: str = ""  # ex: "Prévia Operacional 3T25"


# ---------------------------------------------------------------------------
# Classe base para scrapers de RI
# ---------------------------------------------------------------------------

class RIScraper(ABC):
    """Interface comum para scrapers de portais de Relações com Investidores."""

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; UDA-Pipeline/1.0; "
            "+https://github.com/unb-Sistemas-de-Machine-learning)"
        )
    }

    def __init__(self):
        self.client = httpx.Client(
            headers=self.HEADERS,
            follow_redirects=True,
            timeout=30.0,
        )

    @property
    @abstractmethod
    def empresa(self) -> str:
        """Nome da incorporadora."""

    @abstractmethod
    def descobrir_pdfs(self) -> list[PDFLink]:
        """
        Varre o portal de RI e retorna lista de PDFs de prévias operacionais.
        Deve retornar links de TODOS os trimestres disponíveis (o catálogo
        filtra os já processados).
        """

    def _get_soup(self, url: str) -> Optional[BeautifulSoup]:
        """Helper: faz GET e retorna BeautifulSoup. Retorna None em erro."""
        try:
            resp = self.client.get(url)
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "lxml")
        except Exception as e:
            logger.warning(f"[{self.empresa}] Falha ao acessar {url}: {e}")
            return None

    def baixar_pdf(self, url: str) -> Optional[bytes]:
        """Baixa o PDF e retorna os bytes. Retorna None em erro."""
        try:
            resp = self.client.get(url)
            resp.raise_for_status()
            if "pdf" not in resp.headers.get("content-type", "").lower():
                logger.warning(f"[{self.empresa}] URL não parece PDF: {url}")
            return resp.content
        except Exception as e:
            logger.error(f"[{self.empresa}] Falha ao baixar PDF {url}: {e}")
            return None


# ---------------------------------------------------------------------------
# Scraper MRV
# Portal: https://ri.mrv.com.br
# Seção: Central de Resultados → Prévias Operacionais
# ---------------------------------------------------------------------------

class MRVScraper(RIScraper):
    """
    Scraper para o portal de RI da MRV Engenharia.
    URL base: https://ri.mrv.com.br/listagem-de-resultados
    """

    BASE_URL = "https://ri.mrv.com.br"
    RESULTADOS_URL = "https://ri.mrv.com.br/listagem-de-resultados"

    @property
    def empresa(self) -> str:
        return "MRV"

    def descobrir_pdfs(self) -> list[PDFLink]:
        links: list[PDFLink] = []
        soup = self._get_soup(self.RESULTADOS_URL)
        if not soup:
            return links

        # O portal MRV lista documentos em uma tabela/lista com links .pdf
        # Filtramos por "Prévia" ou "Prévia Operacional" na descrição
        for a in soup.find_all("a", href=True):
            href: str = a["href"]
            texto = a.get_text(strip=True).lower()

            if not href.lower().endswith(".pdf"):
                continue

            # Critério semântico: prévia operacional (dados brutos por trimestre)
            if any(kw in texto for kw in ["prévia", "previa", "operacional", "resultado"]):
                url_completa = href if href.startswith("http") else self.BASE_URL + href
                links.append(PDFLink(
                    url=url_completa,
                    empresa=self.empresa,
                    descricao=a.get_text(strip=True),
                ))

        logger.info(f"[MRV] {len(links)} PDF(s) descoberto(s)")
        return links


# ---------------------------------------------------------------------------
# Scraper Direcional
# Portal: https://ri.direcional.com.br
# ---------------------------------------------------------------------------

class DirecionalScraper(RIScraper):
    """
    Scraper para o portal de RI da Direcional Engenharia.
    URL base: https://ri.direcional.com.br/central-de-resultados
    """

    BASE_URL = "https://ri.direcional.com.br"
    RESULTADOS_URL = "https://ri.direcional.com.br/central-de-resultados"

    @property
    def empresa(self) -> str:
        return "Direcional"

    def descobrir_pdfs(self) -> list[PDFLink]:
        links: list[PDFLink] = []
        soup = self._get_soup(self.RESULTADOS_URL)
        if not soup:
            return links

        for a in soup.find_all("a", href=True):
            href: str = a["href"]
            texto = a.get_text(strip=True).lower()

            if not href.lower().endswith(".pdf"):
                continue

            if any(kw in texto for kw in ["prévia", "previa", "operacional", "resultado"]):
                url_completa = href if href.startswith("http") else self.BASE_URL + href
                links.append(PDFLink(
                    url=url_completa,
                    empresa=self.empresa,
                    descricao=a.get_text(strip=True),
                ))

        logger.info(f"[Direcional] {len(links)} PDF(s) descoberto(s)")
        return links


# ---------------------------------------------------------------------------
# Scraper Tenda
# Portal: https://ri.construtora-tenda.com
# ---------------------------------------------------------------------------

class TendaScraper(RIScraper):
    """
    Scraper para o portal de RI da Construtora Tenda.
    URL base: https://ri.construtora-tenda.com/central-de-resultados
    """

    BASE_URL = "https://ri.construtora-tenda.com"
    RESULTADOS_URL = "https://ri.construtora-tenda.com/central-de-resultados"

    @property
    def empresa(self) -> str:
        return "Tenda"

    def descobrir_pdfs(self) -> list[PDFLink]:
        links: list[PDFLink] = []
        soup = self._get_soup(self.RESULTADOS_URL)
        if not soup:
            return links

        for a in soup.find_all("a", href=True):
            href: str = a["href"]
            texto = a.get_text(strip=True).lower()

            if not href.lower().endswith(".pdf"):
                continue

            if any(kw in texto for kw in ["prévia", "previa", "operacional", "resultado"]):
                url_completa = href if href.startswith("http") else self.BASE_URL + href
                links.append(PDFLink(
                    url=url_completa,
                    empresa=self.empresa,
                    descricao=a.get_text(strip=True),
                ))

        logger.info(f"[Tenda] {len(links)} PDF(s) descoberto(s)")
        return links


# ---------------------------------------------------------------------------
# Pipeline orquestrador
# ---------------------------------------------------------------------------

class CollectorPipeline:
    """
    Orquestra o ciclo completo:
    Descoberta de PDFs → Deduplicação → Download → Extração → Persistência.
    """

    SCRAPERS: list[type[RIScraper]] = [MRVScraper, DirecionalScraper, TendaScraper]

    def __init__(self, catalog: DataCatalog, extractor: PDFExtractor):
        self.catalog = catalog
        self.extractor = extractor
        self.scrapers = [cls() for cls in self.SCRAPERS]

    def executar_ciclo(self) -> dict:
        """Executa um ciclo completo de coleta. Retorna estatísticas."""
        stats = {"descobertos": 0, "ignorados": 0, "processados": 0, "erros": 0}

        for scraper in self.scrapers:
            logger.info(f"--- Varrendo RI: {scraper.empresa} ---")
            try:
                pdfs = scraper.descobrir_pdfs()
            except Exception as e:
                logger.error(f"[{scraper.empresa}] Erro no scraping: {e}")
                continue

            stats["descobertos"] += len(pdfs)

            for pdf_link in pdfs:
                self._processar_pdf(pdf_link, scraper, stats)

        logger.info(f"Ciclo concluído: {stats}")
        return stats

    def _processar_pdf(
        self, pdf_link: PDFLink, scraper: RIScraper, stats: dict
    ) -> None:
        """Processa um único PDF: deduplicação → download → extração → salvar."""

        # 1. Deduplicação rápida por URL (antes de baixar)
        hash_url = self.catalog.hash_url(pdf_link.url)
        if self.catalog.ja_processado(hash_url):
            logger.debug(f"[{pdf_link.empresa}] Ignorado (já processado por URL): {pdf_link.url[:60]}")
            stats["ignorados"] += 1
            return

        # 2. Download do PDF
        logger.info(f"[{pdf_link.empresa}] Baixando: {pdf_link.url}")
        pdf_bytes = scraper.baixar_pdf(pdf_link.url)
        if not pdf_bytes:
            stats["erros"] += 1
            return

        # 3. Hash do conteúdo (mais robusto que hash da URL)
        sha256 = self.catalog.hash_bytes(pdf_bytes)

        # 4. Verificação final de idempotência por conteúdo
        if self.catalog.ja_processado(sha256):
            logger.info(f"[{pdf_link.empresa}] Ignorado (conteúdo idêntico já processado): [{sha256[:8]}]")
            stats["ignorados"] += 1
            return

        # 5. Registrar no catálogo como pendente
        self.catalog.registrar_pdf(sha256, pdf_link.url, pdf_link.empresa)

        # 6. Extração via LLM
        try:
            result = self.extractor.extrair(pdf_bytes, pdf_link.url, sha256)
        except Exception as e:
            logger.error(f"[{pdf_link.empresa}] Erro na extração: {e}")
            self.catalog.marcar_erro(sha256, str(e))
            stats["erros"] += 1
            return

        # 7. Persistência
        self.catalog.salvar_registros(result.registros)
        self.catalog.marcar_processado(sha256)
        stats["processados"] += 1

        # Pausa respeitosa entre requisições (evita sobrecarga dos servidores)
        time.sleep(2)


# ---------------------------------------------------------------------------
# Agendador (CronJob)
# ---------------------------------------------------------------------------

class ScheduledCollector:
    """
    Wraps CollectorPipeline em um scheduler APScheduler.
    Executa o ciclo de coleta automaticamente a cada N horas.
    """

    def __init__(self, pipeline: CollectorPipeline, interval_hours: int = 24):
        self.pipeline = pipeline
        self.interval_hours = interval_hours
        self.scheduler = BackgroundScheduler()

    def iniciar(self) -> None:
        """Inicia o scheduler. Executa imediatamente e depois a cada N horas."""
        self.scheduler.add_job(
            func=self.pipeline.executar_ciclo,
            trigger="interval",
            hours=self.interval_hours,
            id="coleta_ri",
            next_run_time=__import__("datetime").datetime.now(),  # Executa agora
        )
        self.scheduler.start()
        logger.info(
            f"Scheduler iniciado — coleta a cada {self.interval_hours}h"
        )

    def parar(self) -> None:
        self.scheduler.shutdown()
        logger.info("Scheduler encerrado")
