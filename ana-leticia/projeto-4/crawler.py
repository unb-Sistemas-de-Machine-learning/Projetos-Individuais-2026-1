"""
crawler.py — Coleta de PDFs nas Centrais de Resultados (RI)
Implementa polling das páginas de RI das construtoras para detectar novos PDFs.
Estratégia: Polling diário com verificação de hash para idempotência.
"""

from __future__ import annotations
import re
import time
import logging
import requests
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# ── Configuração das fontes de RI ─────────────────────────────────────────────

@dataclass
class RISource:
    empresa: str
    url: str                             # URL da Central de Resultados
    keywords: list[str]                  # Palavras-chave para filtrar links de PDF
    ano_regex: str = r"(202[0-9])"
    trimestre_regex: str = r"(\d)[Tt](?:ri(?:mestre)?)?\.?\s*(\d{2,4})"


RI_SOURCES: list[RISource] = [
    RISource(
        empresa="MRV",
        url="https://ri.mrv.com.br/listagem/central-de-resultados",
        keywords=["prévia", "previa", "operacional", "resultado", "release"],
    ),
    RISource(
        empresa="CURY",
        url="https://ri.construtorascury.com.br/central-de-resultados",
        keywords=["prévia", "previa", "operacional", "resultado"],
    ),
    RISource(
        empresa="TENDA",
        url="https://ri.tenenge.com.br/central-de-resultados",
        keywords=["prévia", "previa", "operacional"],
    ),
    RISource(
        empresa="DIRECIONAL",
        url="https://ri.direcional.com.br/central-de-resultados",
        keywords=["prévia", "previa", "operacional", "resultado"],
    ),
    RISource(
        empresa="PLANO_E_PLANO",
        url="https://ri.planoplano.com.br/central-de-resultados",
        keywords=["prévia", "previa", "operacional"],
    ),
    RISource(
        empresa="PACAEMBU",
        url="https://ri.pacaembuconstrucoes.com.br/central-de-resultados",
        keywords=["prévia", "previa", "operacional"],
    ),
]


@dataclass
class DiscoveredPDF:
    url: str
    empresa: str
    ano: int
    trimestre: str
    tipo: str = "previa_operacional"


# ── Funções auxiliares ────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; UDA-Pipeline/1.0; "
        "+https://github.com/exemplo/uda-pipeline)"
    )
}


def _fetch_page(url: str, timeout: int = 15) -> BeautifulSoup | None:
    """Baixa uma página HTML e retorna BeautifulSoup. Retorna None em caso de erro."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except requests.RequestException as e:
        logger.warning("Erro ao buscar %s: %s", url, e)
        return None


def _infer_trimestre(text: str) -> tuple[int, str] | None:
    """
    Tenta inferir ano e trimestre a partir do texto do link.
    Retorna (ano, 'NTaa') ou None.
    """
    text = text.lower()
    # Padrões: '3t25', '3t2025', '3tri25', '3º tri 2025'
    m = re.search(r"(\d)[ºo°]?\s*t(?:ri(?:mestre)?)?\s*\.?\s*(20)?(\d{2})", text)
    if m:
        tri = m.group(1)
        ano_suffix = m.group(3)
        ano = int("20" + ano_suffix)
        return ano, f"{tri}T{ano_suffix}"
    return None


def _is_pdf_link(href: str) -> bool:
    return href.lower().endswith(".pdf") or "pdf" in urlparse(href).path.lower()


def _contains_keyword(text: str, keywords: list[str]) -> bool:
    text_lower = text.lower()
    return any(kw.lower() in text_lower for kw in keywords)


# ── Crawler principal ─────────────────────────────────────────────────────────

def crawl_source(source: RISource) -> list[DiscoveredPDF]:
    """
    Varre a página de RI de uma empresa e retorna lista de PDFs descobertos.
    Estratégia: busca links de PDF com palavras-chave operacionais.
    """
    logger.info("Crawling %s → %s", source.empresa, source.url)
    soup = _fetch_page(source.url)
    if soup is None:
        return []

    discovered: list[DiscoveredPDF] = []
    base = source.url

    for tag in soup.find_all("a", href=True):
        href: str = tag["href"]
        link_text = tag.get_text(strip=True)
        full_url = urljoin(base, href)

        # Filtra apenas PDFs com palavras-chave relevantes
        if not _is_pdf_link(full_url):
            continue
        if not _contains_keyword(link_text + " " + full_url, source.keywords):
            continue

        # Infere período
        period = _infer_trimestre(link_text + " " + full_url)
        if period is None:
            logger.debug("Não foi possível inferir período para: %s", full_url)
            continue

        ano, trimestre = period
        discovered.append(
            DiscoveredPDF(
                url=full_url,
                empresa=source.empresa,
                ano=ano,
                trimestre=trimestre,
                tipo="previa_operacional",
            )
        )

    logger.info("%s: %d PDFs descobertos", source.empresa, len(discovered))
    return discovered


def crawl_all_sources(sources: list[RISource] | None = None, delay: float = 2.0) -> list[DiscoveredPDF]:
    """
    Varre todas as fontes de RI com delay entre requisições
    (respeito ao servidor remoto).
    """
    sources = sources or RI_SOURCES
    all_found: list[DiscoveredPDF] = []
    for source in sources:
        pdfs = crawl_source(source)
        all_found.extend(pdfs)
        time.sleep(delay)  # Rate limiting educado
    return all_found


# ── Download do PDF ───────────────────────────────────────────────────────────

def download_pdf(url: str) -> bytes | None:
    """Baixa o PDF e retorna bytes brutos. Retorna None em caso de falha."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30, stream=True)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if "pdf" not in content_type and not url.lower().endswith(".pdf"):
            logger.warning("URL pode não ser PDF: %s (Content-Type: %s)", url, content_type)
        return resp.content
    except requests.RequestException as e:
        logger.error("Falha ao baixar PDF %s: %s", url, e)
        return None
