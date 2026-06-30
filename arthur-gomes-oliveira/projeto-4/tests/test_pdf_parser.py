"""
Testa o parser de PDF com o Boletim de Conjuntura 2025 3T (Layout 1 — tabular institucional).
Requer o arquivo exemplo_Boletim_Conjuntura_2025_3T.pdf na raiz do repo do projeto-4.
"""
import os
import pytest
from app.pipeline.pdf_parser import extrair_paginas, _pagina_tem_dados

PDF_EXEMPLO = os.path.join(
    os.path.dirname(__file__),
    "..",
    "..",
    "..",
    "projeto-individual-4",
    "exemplo_Boletim_Conjuntura_2025_3T.pdf",
)


def test_pagina_tem_dados_positivo():
    assert _pagina_tem_dados("Vendas: 1.234 unidades em 2025") is True


def test_pagina_tem_dados_negativo():
    assert _pagina_tem_dados("Capa do Relatório — Ministério das Cidades") is False


def test_pagina_tem_dados_limiar():
    # exatamente 3 dígitos — deve passar
    assert _pagina_tem_dados("abc 123 xyz") is True
    # apenas 2 dígitos — deve rejeitar
    assert _pagina_tem_dados("abc 12 xyz") is False


@pytest.mark.skipif(not os.path.exists(PDF_EXEMPLO), reason="PDF de exemplo não encontrado")
def test_extrair_paginas_boletim():
    paginas = extrair_paginas(PDF_EXEMPLO)
    assert len(paginas) > 0, "Nenhuma página com dados foi extraída do Boletim."
    for p in paginas:
        assert p.texto.strip() != "", f"Página {p.numero} retornou texto vazio."
        assert _pagina_tem_dados(p.texto), f"Página {p.numero} passou o filtro mas não tem dados."
