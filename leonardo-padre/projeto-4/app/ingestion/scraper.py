"""
Scraper: visit each company's RI portal and collect PDF URLs
that match the quarterly operational preview keywords.
"""
import logging
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from app.config import (
    COMPANIES,
    PREVIEW_KEYWORDS,
    REQUEST_HEADERS,
    REQUEST_TIMEOUT,
)

logger = logging.getLogger(__name__)


def _is_preview_link(text: str) -> bool:
    """Return True if link text matches any operational-preview keyword."""
    lower = text.lower()
    return any(kw in lower for kw in PREVIEW_KEYWORDS)


def _base_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def scrape_company(company: str, portal_url: str) -> list[dict]:
    """
    Crawl a single RI portal and return a list of candidate PDF records::

        [{"company": str, "url": str, "title": str}, ...]
    """
    found: list[dict] = []

    try:
        resp = requests.get(
            portal_url,
            headers=REQUEST_HEADERS,
            timeout=REQUEST_TIMEOUT,
            allow_redirects=True,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Could not reach %s portal: %s", company, exc)
        return found

    soup = BeautifulSoup(resp.text, "html.parser")
    base = _base_url(resp.url)

    for tag in soup.find_all("a", href=True):
        href: str = tag["href"]
        link_text: str = tag.get_text(separator=" ", strip=True)
        combined = f"{link_text} {href}".lower()

        if not _is_preview_link(combined):
            continue

        # Resolve relative URLs
        full_url = href if href.startswith("http") else urljoin(base, href)

        # Accept links to PDFs or to pages that may host PDFs
        if href.lower().endswith(".pdf") or _is_preview_link(link_text):
            found.append(
                {"company": company, "url": full_url, "title": link_text}
            )
            logger.info("[%s] Found candidate: %s", company, full_url)

    return found


def scrape_all() -> list[dict]:
    """Scrape all monitored companies and aggregate results."""
    results: list[dict] = []
    for company, url in COMPANIES.items():
        results.extend(scrape_company(company, url))
    return results
