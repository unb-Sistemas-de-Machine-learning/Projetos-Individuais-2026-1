from __future__ import annotations

from pathlib import Path

import fitz
import requests

from uda_pipeline.domain.schemas import PdfArtifact
from uda_pipeline.services.fingerprint import build_document_hash


def download_pdf(pdf_url: str, timeout_seconds: int = 60) -> bytes:
    response = requests.get(pdf_url, timeout=timeout_seconds)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "").lower()
    if "pdf" not in content_type and not pdf_url.lower().endswith(".pdf"):
        raise ValueError(f"URL does not look like a PDF: {pdf_url}")
    return response.content


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    document = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        pages = []
        for page_number, page in enumerate(document, start=1):
            page_text = page.get_text("text").strip()
            if page_text:
                pages.append(f"[PAGE {page_number}]\n{page_text}")
    finally:
        document.close()
    return "\n\n".join(pages)


def save_pdf_bytes(raw_dir: Path, company: str, document_hash: str, pdf_bytes: bytes) -> Path:
    company_dir = raw_dir / company.lower().replace(" ", "_")
    company_dir.mkdir(parents=True, exist_ok=True)
    file_path = company_dir / f"{document_hash}.pdf"
    file_path.write_bytes(pdf_bytes)
    return file_path


def process_pdf(company: str, pdf_url: str, raw_dir: Path) -> PdfArtifact:
    pdf_bytes = download_pdf(pdf_url)
    document_hash = build_document_hash(pdf_url, pdf_bytes)
    pdf_path = save_pdf_bytes(raw_dir, company, document_hash, pdf_bytes)
    extracted_text = extract_text_from_pdf(pdf_bytes)
    return PdfArtifact(
        company=company,
        source_url=pdf_url,
        document_hash=document_hash,
        pdf_path=str(pdf_path),
        extracted_text=extracted_text,
        extraction_status="processed",
    )
