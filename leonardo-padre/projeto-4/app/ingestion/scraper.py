"""
Scraper de portais RI — Plataforma MZ Group com Playwright.

Usa Playwright (headless Chromium) porque os portais renderizam os cards
de documentos via JavaScript. O HTML estático não contém os links.

Filtros aplicados em _extract_links para evitar links desnecessários:
  1. Texto do card deve conter palavra-chave de resultado (PREVIEW_KEYWORDS).
  2. O href deve ser URL da plataforma MZ File Manager (MZ_FILE_KEYWORDS).
  3. O href não pode conter padrão bloqueado (BLOCKED_URL_PATTERNS):
     YouTube, Vimeo, redes sociais, imagens, vídeos, mailto, javascript.
  4. Deduplicação por URL completa.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from app.config import (
    BLOCKED_URL_PATTERNS,
    COMPANIES,
    MZ_FILE_KEYWORDS,
    PREVIEW_KEYWORDS,
    REQUEST_HEADERS,
    REQUEST_TIMEOUT,
)

logger = logging.getLogger(__name__)


# -----------------------------
# DATA MODEL
# -----------------------------
@dataclass
class PDFLink:
    url: str
    empresa: str
    descricao: str = ""


# -----------------------------
# MZ FILE MANAGER DETECTION
# -----------------------------
def _is_mz_file(url: str) -> bool:
    lower = url.lower()
    return any(k in lower for k in MZ_FILE_KEYWORDS)


# -----------------------------
# BLOCKED URL DETECTION
# -----------------------------
def _is_blocked(url: str) -> bool:
    """Rejeita vídeos, imagens, redes sociais e outros links não-documento."""
    lower = url.lower()
    return any(p in lower for p in BLOCKED_URL_PATTERNS)


# -----------------------------
# KEYWORD MATCHING
# -----------------------------
def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _is_target_document(text: str) -> bool:
    """O texto contém ao menos uma palavra-chave de documento de resultado."""
    normalized = _normalize(text)
    return any(_normalize(kw) in normalized for kw in PREVIEW_KEYWORDS)


# -----------------------------
# PLAYWRIGHT FETCH
# -----------------------------
def _fetch_html(url: str) -> str:
    logger.info("Acessando página: %s", url)
    timeout_ms = int(REQUEST_TIMEOUT * 1000)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(extra_http_headers=REQUEST_HEADERS)
        page = context.new_page()

        captured_requests: set[str] = set()

        def on_response(response):
            if "mzfilemanager" in response.url.lower():
                logger.debug("Capturado via network: %s", response.url)
                captured_requests.add(response.url)

        page.on("response", on_response)
        page.goto(url, wait_until="networkidle", timeout=timeout_ms)
        page.wait_for_timeout(4000)
        html = page.content()
        browser.close()

    logger.info(
        "Página carregada (%d bytes) | arquivos capturados via network: %d",
        len(html), len(captured_requests),
    )
    return html


# -----------------------------
# EXTRACTION LOGIC
# -----------------------------
def _extract_links(company: str, page_url: str, html: str) -> list[PDFLink]:
    logger.info("[%s] Extraindo documentos", company)

    soup = BeautifulSoup(html, "html.parser")
    results: list[PDFLink] = []
    seen: set[str] = set()

    cards = soup.find_all(["a", "div", "li"])
    logger.debug("[%s] %d elementos analisados", company, len(cards))

    for element in cards:
        text = element.get_text(" ", strip=True)

        if not text or not _is_target_document(text):
            continue

        for a in element.find_all("a", href=True):
            href = a.get("href", "").strip()
            if not href:
                continue

            full_url = urljoin(page_url, href)

            # Filtro 1: deve ser arquivo MZ
            if not _is_mz_file(full_url):
                logger.debug("[%s] Ignorado (não é MZ): %s", company, full_url[:80])
                continue

            # Filtro 2: não pode ser padrão bloqueado
            if _is_blocked(full_url):
                logger.debug("[%s] Ignorado (bloqueado): %s", company, full_url[:80])
                continue

            # Filtro 3: deduplicação
            if full_url in seen:
                continue

            seen.add(full_url)
            results.append(PDFLink(url=full_url, empresa=company, descricao=text[:300]))
            logger.info("[%s] Documento encontrado: %s", company, full_url)

    logger.info("[%s] Total encontrado: %d", company, len(results))
    return results


# -----------------------------
# PER COMPANY
# -----------------------------
def discover_company(company: str, url: str) -> list[PDFLink]:
    logger.info("Iniciando scraping: %s", company)
    html = _fetch_html(url)
    results = _extract_links(company, url, html)
    logger.info("Finalizado %s (%d docs)", company, len(results))
    return results


# -----------------------------
# PUBLIC API
# -----------------------------
def discover_all() -> list[PDFLink]:
    logger.info("Iniciando scraping geral (%d empresas)", len(COMPANIES))
    all_results: list[PDFLink] = []
    for company, url in COMPANIES.items():
        try:
            all_results.extend(discover_company(company, url))
        except Exception:
            logger.exception("[%s] Erro no scraping.", company)
    logger.info("Scraping finalizado | total docs: %d", len(all_results))
    return all_results
