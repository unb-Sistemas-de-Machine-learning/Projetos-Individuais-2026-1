from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from uda_pipeline.domain.schemas import DiscoveredPdf


@dataclass(frozen=True)
class PdfLink:
    url: str
    text: str
    published_year: int | None = None
    published_quarter: int | None = None


@dataclass(frozen=True)
class ListingPageResult:
    company: str
    listing_url: str
    pdf_links: list[PdfLink]

    @property
    def pdf_urls(self) -> list[str]:
        return [link.url for link in self.pdf_links]


PREVIEW_KEYWORDS = (
    "previa operacional",
    "prévia operacional",
    "pre operacional",
    "operational preview",
    "preview operacional",
)


def _normalize_text(value: str) -> str:
    return (
        value.lower()
        .replace("á", "a")
        .replace("ã", "a")
        .replace("â", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("õ", "o")
        .replace("ú", "u")
        .replace("ç", "c")
    )


def infer_period(text: str) -> tuple[int | None, int | None]:
    normalized = _normalize_text(text)
    patterns = (
        r"(?<!\d)([1-4])t\s*(20\d{2}|\d{2})(?!\d)",
        r"(?<!\d)(20\d{2})\s*[-_/ ]?\s*([1-4])t(?!\d)",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if not match:
            continue
        first, second = match.groups()
        if first.startswith("20"):
            year = int(first)
            quarter = int(second)
        else:
            quarter = int(first)
            year = int(second)
            if year < 100:
                year += 2000
        return year, quarter
    return None, None


def is_operational_preview(text: str) -> bool:
    normalized = _normalize_text(text)
    return any(keyword in normalized for keyword in PREVIEW_KEYWORDS)


def fetch_listing_page(listing_url: str, timeout_seconds: int = 30) -> str:
    response = requests.get(listing_url, timeout=timeout_seconds)
    response.raise_for_status()
    return response.text


def discover_pdf_urls(company: str, listing_url: str, html: str) -> ListingPageResult:
    soup = BeautifulSoup(html, "html.parser")
    pdf_links_by_url: dict[str, PdfLink] = {}

    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        candidate_url = urljoin(listing_url, href)
        normalized = candidate_url.lower()
        if ".pdf" in normalized or normalized.endswith("pdf"):
            link_text = " ".join(anchor.get_text(" ", strip=True).split())
            context = f"{link_text} {candidate_url}"
            year, quarter = infer_period(context)
            pdf_links_by_url[candidate_url] = PdfLink(
                url=candidate_url,
                text=link_text,
                published_year=year,
                published_quarter=quarter,
            )

    all_links = sorted(pdf_links_by_url.values(), key=lambda item: item.url)
    preview_links = [link for link in all_links if is_operational_preview(f"{link.text} {link.url}")]
    selected_links = preview_links or all_links

    return ListingPageResult(company=company, listing_url=listing_url, pdf_links=selected_links)


def build_discovered_pdfs(company: str, listing_url: str, pdf_links: list[PdfLink] | list[str]) -> list[DiscoveredPdf]:
    discovered: list[DiscoveredPdf] = []
    for item in pdf_links:
        if isinstance(item, str):
            pdf_url = item
            link_text = None
            published_year, published_quarter = infer_period(item)
        else:
            pdf_url = item.url
            link_text = item.text
            published_year = item.published_year
            published_quarter = item.published_quarter
        discovered.append(
            DiscoveredPdf(
                company=company,
                listing_url=listing_url,
                pdf_url=pdf_url,
                source_url=pdf_url,
                link_text=link_text,
                published_year=published_year,
                published_quarter=published_quarter,
            )
        )
    return discovered
