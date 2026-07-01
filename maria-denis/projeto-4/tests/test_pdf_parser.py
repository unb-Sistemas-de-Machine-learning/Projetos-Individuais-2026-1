"""Testes de chunking full-scan e semântico (pdf_parser.py).

Usa PDFs sintéticos gerados em memória via PyMuPDF, não PDFs reais de
incorporadoras — a validação com documentos reais é tarefa da Fase 2
do plan.md, que depende de obtenção manual de exemplares.
"""

import pymupdf

from app.extraction.pdf_parser import (
    EstrategiaChunking,
    escolher_estrategia,
    extrair_paginas,
    montar_chunks,
    paginas_para_fallback_imagem,
)


def _criar_pdf(caminho, textos_por_pagina):
    documento = pymupdf.open()
    for texto in textos_por_pagina:
        pagina = documento.new_page()
        if texto:
            pagina.insert_text((50, 72), texto)
    documento.save(str(caminho))
    documento.close()


def test_extrai_paginas_numeradas_a_partir_de_1(tmp_path):
    caminho = tmp_path / "documento.pdf"
    _criar_pdf(caminho, ["Receita: R$ 100 milhoes", "Lucro: R$ 20 milhoes"])

    paginas = extrair_paginas(str(caminho))

    assert [p.numero for p in paginas] == [1, 2]
    assert "Receita" in paginas[0].texto


def test_escolhe_full_scan_para_documento_curto(tmp_path):
    caminho = tmp_path / "boletim.pdf"
    _criar_pdf(caminho, ["Tabela trimestral com dados financeiros completos"] * 3)

    paginas = extrair_paginas(str(caminho))

    assert escolher_estrategia(paginas) is EstrategiaChunking.FULL_SCAN
    assert len(montar_chunks(paginas)) == 1


def test_escolhe_chunking_semantico_para_documento_longo(tmp_path):
    caminho = tmp_path / "apresentacao.pdf"
    texto_slide = "Slide com texto suficiente para nao cair no fallback de imagem"
    _criar_pdf(caminho, [texto_slide] * 12)

    paginas = extrair_paginas(str(caminho))

    assert escolher_estrategia(paginas) is EstrategiaChunking.CHUNKING_SEMANTICO


def test_paginas_com_pouco_texto_vao_para_fallback_de_imagem(tmp_path):
    caminho = tmp_path / "slide_com_grafico.pdf"
    texto_normal = "Texto normal de um slide com conteudo textual suficiente para passar do limiar"
    textos = [texto_normal] * 5 + [""]
    _criar_pdf(caminho, textos)

    paginas = extrair_paginas(str(caminho))

    assert paginas_para_fallback_imagem(paginas) == [6]
