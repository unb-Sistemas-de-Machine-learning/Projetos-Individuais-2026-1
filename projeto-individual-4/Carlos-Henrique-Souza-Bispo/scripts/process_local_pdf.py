from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from catalog.catalog_db import is_hash_known, init_db
from main import infer_period, run_pipeline, setup_logging
from scraper.ri_scraper import compute_sha256_from_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Processa um PDF local usando o pipeline UDA.")
    parser.add_argument("pdf_path", help="Caminho do PDF local")
    parser.add_argument("--empresa", required=True, help="Empresa de referencia")
    parser.add_argument("--url", default=None, help="URL original do PDF, se conhecida")
    parser.add_argument("--ano", type=int, default=None)
    parser.add_argument("--trimestre", type=int, choices=[1, 2, 3, 4], default=None)
    parser.add_argument("--force", action="store_true", help="Reprocessa mesmo se o hash ja existir com sucesso")
    args = parser.parse_args()

    setup_logging()
    init_db()

    pdf_path = Path(args.pdf_path)
    pdf_hash = compute_sha256_from_file(pdf_path)
    if is_hash_known(pdf_hash) and not args.force:
        logging.info("PDF ja processado com sucesso: %s", pdf_hash)
        return

    ano, trimestre = infer_period(str(pdf_path), args.ano, args.trimestre)
    url = args.url or pdf_path.resolve().as_uri()
    logging.info("Processando %s como %s %sT%s", pdf_path, args.empresa, trimestre, ano)
    run_pipeline(
        {
            "company": args.empresa,
            "url": url,
            "hash": pdf_hash,
            "bytes": pdf_path.read_bytes(),
        }
    )


if __name__ == "__main__":
    main()
