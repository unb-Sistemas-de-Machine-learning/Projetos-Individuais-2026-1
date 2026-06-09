from __future__ import annotations

import hashlib
import logging
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .companies import COMPANIES, Company

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PDF_CACHE_DIR = PROJECT_ROOT / "data" / "pdfs"
PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
}


def _normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return ascii_text.lower()


def get_page_html(url: str, timeout: int = 30) -> str | None:
    try:
        response = requests.get(url, headers=HEADERS, timeout=timeout)
        response.raise_for_status()
        return response.text
    except requests.RequestException:
        logger.exception("Erro ao acessar %s", url)
        return None


def extract_pdf_links(html: str, company: Company) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select("a[href]")
    pdf_urls: list[str] = []
    seen_urls: set[str] = set()

    for link in links:
        href = link.get("href") or ""
        if not href:
            continue
        parent = link.find_parent(["tr", "li", "article", "section", "div"])
        parent_text = parent.get_text(" ", strip=True) if parent else ""
        label = " ".join(
            part
            for part in [
                link.get_text(" ", strip=True),
                parent_text,
                link.get("title") or "",
                link.get("aria-label") or "",
                href,
            ]
            if part
        )
        normalized_label = _normalize_text(label)
        if any(keyword in normalized_label for keyword in company.pdf_keywords):
            full_url = urljoin(company.base_url, href)
            if full_url not in seen_urls:
                seen_urls.add(full_url)
                pdf_urls.append(full_url)

    logger.info("[%s] %s PDFs candidatos encontrados", company.name, len(pdf_urls))
    return pdf_urls


def discover_company_pdf_urls(company: Company, max_links: int | None = None) -> list[str]:
    """Descobre links candidatos de previas operacionais sem baixar os PDFs."""
    logger.info("Descobrindo PDFs no portal RI de %s", company.name)
    html = get_page_html(company.ri_url)
    if not html:
        return []

    pdf_urls = extract_pdf_links(html, company)
    if max_links:
        return pdf_urls[:max_links]
    return pdf_urls


def compute_sha256_from_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def compute_sha256_from_file(path: str | Path) -> str:
    sha256 = hashlib.sha256()
    with Path(path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def download_pdf(url: str, timeout: int = 60) -> bytes | None:
    try:
        response = requests.get(url, headers=HEADERS, timeout=timeout, stream=True)
        response.raise_for_status()
        content = response.content
        content_type = response.headers.get("Content-Type", "")
        if not content.startswith(b"%PDF") and "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
            logger.warning("URL nao parece PDF: %s (%s)", url, content_type)
            return None
        return content
    except requests.RequestException:
        logger.exception("Erro ao baixar PDF %s", url)
        return None


def compute_sha256_from_url(url: str) -> tuple[str | None, bytes | None]:
    content = download_pdf(url)
    if content is None:
        return None, None
    return compute_sha256_from_bytes(content), content


def save_pdf_locally(content: bytes, company_name: str, pdf_hash: str) -> Path:
    safe_company = re.sub(r"[^A-Za-z0-9_-]+", "_", company_name).strip("_") or "empresa"
    filepath = PDF_CACHE_DIR / f"{safe_company}_{pdf_hash[:12]}.pdf"
    if not filepath.exists():
        filepath.write_bytes(content)
        logger.info("PDF salvo em %s", filepath)
    return filepath


def scrape_company(company: Company, max_pdfs: int | None = None) -> list[dict]:
    logger.info("Verificando portal RI de %s", company.name)
    pdf_urls = discover_company_pdf_urls(company, max_links=max_pdfs)

    results: list[dict] = []
    for url in pdf_urls:
        time.sleep(2)
        pdf_hash, pdf_bytes = compute_sha256_from_url(url)
        if pdf_hash and pdf_bytes:
            results.append({"company": company.name, "url": url, "hash": pdf_hash, "bytes": pdf_bytes})
    return results


def scrape_all_companies(max_pdfs_per_company: int | None = None) -> list[dict]:
    all_results: list[dict] = []
    for company in COMPANIES:
        try:
            all_results.extend(scrape_company(company, max_pdfs=max_pdfs_per_company))
            time.sleep(5)
        except Exception:
            logger.exception("Erro inesperado ao processar %s", company.name)
    logger.info("Scraping completo: %s PDFs encontrados", len(all_results))
    return all_results
