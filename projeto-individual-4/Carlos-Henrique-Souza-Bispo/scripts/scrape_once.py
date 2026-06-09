from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from catalog.catalog_db import init_db, is_hash_known
from main import run_pipeline, setup_logging
from scraper.companies import COMPANIES
from scraper.ri_scraper import discover_company_pdf_urls, scrape_company


def select_companies(name: str | None):
    if not name:
        return COMPANIES

    normalized = name.lower().replace(" ", "").replace("&", "")
    selected = [
        company
        for company in COMPANIES
        if company.name.lower().replace(" ", "").replace("&", "") == normalized
    ]
    if not selected:
        known = ", ".join(company.name for company in COMPANIES)
        raise SystemExit(f"Empresa nao configurada: {name}. Opcoes: {known}")
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Executa uma varredura imediata nos portais RI configurados."
    )
    parser.add_argument("--empresa", help="Filtra uma empresa: MRV, Cury, Tenda, Plano&Plano, Direcional ou Pacaembu")
    parser.add_argument("--max-links", type=int, default=3, help="Limite de PDFs candidatos por empresa")
    parser.add_argument("--processar", action="store_true", help="Baixa e processa PDFs novos encontrados")
    parser.add_argument("--force", action="store_true", help="Processa mesmo se o hash ja existe com sucesso")
    args = parser.parse_args()

    setup_logging()
    init_db()

    companies = select_companies(args.empresa)
    for company in companies:
        print(f"\n[{company.name}] Portal RI: {company.ri_url}")

        if not args.processar:
            urls = discover_company_pdf_urls(company, max_links=args.max_links)
            if not urls:
                print("  Nenhum PDF candidato encontrado via requests/BeautifulSoup.")
            for url in urls:
                print(f"  - {url}")
            continue

        pdfs = scrape_company(company, max_pdfs=args.max_links)
        if not pdfs:
            print("  Nenhum PDF baixado/processavel encontrado.")
            continue

        for pdf_data in pdfs:
            known = is_hash_known(pdf_data["hash"])
            if known and not args.force:
                print(f"  SKIP ja processado: {pdf_data['url']}")
                continue

            print(f"  PROCESSANDO: {pdf_data['url']}")
            run_pipeline(pdf_data)


if __name__ == "__main__":
    main()
