"""Fixtures de teste: catálogo isolado em tmp + geração de PDFs sintéticos.

Os dois layouts (tabela e slides) materializam o critério de resiliência: o mesmo
código deve extrair valores absolutos de formatos diferentes.
"""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from src.uda import catalog as catalog_mod
from src.uda.config import SETTINGS


def make_pdf(text: str) -> bytes:
    """Gera um PDF de uma página a partir de texto (para fixtures de layout)."""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(36, 36, 560, 800), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


# --- Dois layouts diferentes, mesmos dados absolutos para Tenda 1T26 ---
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

DESTAQUES OPERACIONAIS
+18% de crescimento a/a   <- variação de marketing (deve ser ignorada)

VGV Lançado: R$ 1,5 bilhão
Unidades Lançadas: 4.200

Vendas Líquidas (VGV): R$ 1,35 bilhão
Unidades Vendidas: 3.900
Distratos: R$ 60 milhões
VSO: 19,2%
Banco de Terrenos: R$ 12,5 bilhões
"""


@pytest.fixture
def pdf_tabela() -> bytes:
    return make_pdf(LAYOUT_TABELA)


@pytest.fixture
def pdf_slides() -> bytes:
    return make_pdf(LAYOUT_SLIDES)


@pytest.fixture
def tmp_catalog(tmp_path, monkeypatch):
    """Aponta o Catálogo para um SQLite temporário, isolando cada teste."""
    tmp_settings = dataclasses.replace(SETTINGS, catalog_path=tmp_path / "catalog.db")
    monkeypatch.setattr(catalog_mod, "SETTINGS", tmp_settings)
    return tmp_settings


@pytest.fixture
def boletim_real_bytes() -> bytes:
    """Boletim de Conjuntura 3T25 fornecido pela disciplina (só % de variação)."""
    p = Path(__file__).resolve().parents[3] / "projeto-individual-4" / "exemplo_Boletim_Conjuntura_2025_3T.pdf"
    return p.read_bytes()
