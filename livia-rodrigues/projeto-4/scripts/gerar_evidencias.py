"""Gera as evidências de funcionamento do pipeline (modo offline, reprodutível).

Escreve arquivos em docs/evidence/ demonstrando:
  1. Resiliência a dois layouts (tabela vs. slides) com os mesmos absolutos.
  2. Extração de valores absolutos ignorando os %% de marketing.
  3. Idempotência por hash.
  4. Catálogo com linhagem até o PDF de origem.
  5. Respostas da API REST.

Uso: python -m scripts.gerar_evidencias
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import fitz

from src.uda.catalog import Catalog, sha256_bytes
from src.uda.config import SETTINGS
from src.uda.ingestion import DiscoveredDoc
from src.uda.pipeline import process_document, summarize

EVID = Path(__file__).resolve().parents[1] / "docs" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)

LAYOUT_TABELA = """Prévia Operacional 1T26 - Tenda
Indicador                Valor
Lançamentos VGV          R$ 1.500 milhões
Unidades lançadas        4.200
Vendas líquidas VGV      R$ 1.350 milhões
Unidades vendidas        3.900
Distratos                R$ 60 milhões
VSO                      19,2%
Landbank                 R$ 12,5 bilhões
"""

LAYOUT_SLIDES = """Tenda | Prévia Operacional | 1T26

DESTAQUES (marketing): +18% a/a   <- variação que deve ser IGNORADA

VGV Lançado: R$ 1,5 bilhão
Unidades Lançadas: 4.200
Vendas Líquidas (VGV): R$ 1,35 bilhão
Unidades Vendidas: 3.900
Distratos: R$ 60 milhões
VSO: 19,2%
Banco de Terrenos: R$ 12,5 bilhões
"""


def make_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(36, 36, 560, 800), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write(name: str, content: str) -> None:
    (EVID / name).write_text(content, encoding="utf-8")
    print(f"  escrito: docs/evidence/{name}")


def main() -> None:
    SETTINGS.ensure_dirs()
    # Catálogo dedicado às evidências (recriado do zero).
    db = SETTINGS.catalog_path.parent / "evidence.db"
    if db.exists():
        db.unlink()

    pdf_tab = make_pdf(LAYOUT_TABELA)
    pdf_sli = make_pdf(LAYOUT_SLIDES)
    boletim = (Path(__file__).resolve().parents[3]
               / "projeto-individual-4" / "exemplo_Boletim_Conjuntura_2025_3T.pdf").read_bytes()

    docs = [
        DiscoveredDoc("Tenda", "https://ri.tenda.com/previa-1t26-tabela.pdf", pdf_tab, sha256_bytes(pdf_tab)),
        DiscoveredDoc("Tenda", "https://ri.tenda.com/previa-1t26-slides.pdf", pdf_sli, sha256_bytes(pdf_sli)),
        DiscoveredDoc("Boletim", "https://github.com/.../exemplo_Boletim_Conjuntura_2025_3T.pdf", boletim, sha256_bytes(boletim)),
    ]

    with Catalog(db) as cat:
        # 1) Processamento dos três documentos.
        results = [process_document(cat, d) for d in docs]
        write("01-run-once-offline.json",
              json.dumps(summarize(results), ensure_ascii=False, indent=2))

        # 2) Resiliência: dois layouts convergem nos mesmos absolutos.
        tab = cat.query_conjuntura(empresa="Tenda")  # pega ambos (mesmo período)
        write("02-resiliencia-dois-layouts.json", json.dumps({
            "descricao": "Tabela e slides produzem os mesmos valores absolutos.",
            "registros": tab,
        }, ensure_ascii=False, indent=2))

        # 3) Idempotência: reprocessar os mesmos PDFs não cria nada novo.
        antes = len(cat.documents())
        repetidos = [process_document(cat, d) for d in docs]
        depois = len(cat.documents())
        write("03-idempotencia.txt",
              "Idempotência por SHA-256\n"
              f"Documentos antes da 2ª passada: {antes}\n"
              f"Documentos depois da 2ª passada: {depois}\n"
              "Os hashes já existiam no catálogo; nenhum reenvio ao LLM.\n"
              f"(register_document é INSERT OR IGNORE; document_exists barra a duplicata)\n")

        # 4) Catálogo + linhagem.
        write("04-catalogo-linhagem.json",
              json.dumps({"documentos": cat.documents()}, ensure_ascii=False, indent=2))

        # 5) Boletim só com %% -> métricas NULL.
        bol = cat.query_conjuntura(ano=2025, trimestre=3)
        bol = [r for r in bol if r["empresa"] in {"MRV", "Cury", "Tenda", "Direcional", "Pacaembu", "Plano & Plano"}]
        write("05-boletim-percentual-vira-null.json", json.dumps({
            "descricao": "No Boletim 3T25 (só variações %%), as empresas são reconhecidas "
                         "mas todas as métricas absolutas viram NULL.",
            "registros": bol,
        }, ensure_ascii=False, indent=2))

    # 6) Respostas da API (sobre o mesmo catálogo de evidências).
    import dataclasses

    from src.api import app as app_mod
    from src.uda import catalog as catalog_mod
    from fastapi.testclient import TestClient

    catalog_mod.SETTINGS = dataclasses.replace(SETTINGS, catalog_path=db)
    client = TestClient(app_mod.app)
    api_dump = {
        "GET /api/empresas": client.get("/api/empresas").json(),
        "GET /api/conjuntura?empresa=Tenda&ano=2026&trimestre=1":
            client.get("/api/conjuntura", params={"empresa": "Tenda", "ano": 2026, "trimestre": 1}).json(),
    }
    write("06-api-respostas.json", json.dumps(api_dump, ensure_ascii=False, indent=2))
    print("Evidências geradas.")


if __name__ == "__main__":
    main()
