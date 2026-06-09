from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from processing.pdf_reader import extract_pages


def diagnosticar_pdf(pdf_path: str) -> None:
    pages = extract_pages(pdf_path)
    print("=" * 60)
    print(f"Arquivo: {pdf_path}")
    print(f"Paginas: {len(pages)}")
    print("=" * 60)
    for page in pages:
        words = len(page.text.split())
        preview = page.text[:220].replace("\n", " ")
        print(
            f"Pagina {page.page_number}: {words} palavras | "
            f"operacional={page.has_table} | numeros={page.has_numbers}"
        )
        if preview:
            print(f"  Previa: {preview}...")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Uso: python scripts/diagnostico_pdf.py caminho/arquivo.pdf")
    diagnosticar_pdf(sys.argv[1])
