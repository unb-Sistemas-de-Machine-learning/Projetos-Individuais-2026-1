"""Testes do scraper com HTML mockado (sem rede real)."""

from unittest.mock import MagicMock

import pytest

from app.ingestion.scraper import _parece_relevante, descobrir_novos_documentos


def _sessao_mock(html: str, status: int = 200) -> MagicMock:
    resposta = MagicMock()
    resposta.text = html
    resposta.status_code = status
    resposta.raise_for_status = MagicMock()

    sessao = MagicMock()
    sessao.get.return_value = resposta
    return sessao


EMPRESA_TESTE = {
    "nome": "MRV",
    "ticker": "MRVE3",
    "url_ri": "https://ri.mrv.com.br/central-de-resultados",
}

HTML_COM_PDFS = """
<html><body>
  <a href="/documentos/mrv-previa-1t26.pdf">Prévia operacional 1T26</a>
  <a href="/documentos/mrv-release-4t25.pdf">Release resultados 4T25</a>
  <a href="/documentos/ata-agm-2025.pdf">Ata da assembleia geral 2025</a>
  <a href="/pagina-interna">Página sem PDF</a>
</body></html>
"""

HTML_SEM_PDFS_RELEVANTES = """
<html><body>
  <a href="/docs/prospecto-emissao.pdf">Prospecto de emissão de debêntures</a>
  <a href="/docs/politica-dividendos.pdf">Política de dividendos</a>
</body></html>
"""


def test_parece_relevante_aceita_previa():
    assert _parece_relevante("Prévia operacional 1T26", "/docs/previa-1t26.pdf") is True


def test_parece_relevante_aceita_release():
    assert _parece_relevante("Release resultados 4T25", "/docs/release-4t25.pdf") is True


def test_parece_relevante_rejeita_ata():
    assert _parece_relevante("Ata da assembleia geral", "/docs/ata-agm.pdf") is False


def test_descobrir_retorna_pdfs_relevantes():
    sessao = _sessao_mock(HTML_COM_PDFS)
    resultado = descobrir_novos_documentos(EMPRESA_TESTE, set(), sessao=sessao)

    nomes = [r["nome"] for r in resultado]
    assert any("1T26" in n or "Prévia" in n for n in nomes)
    assert any("4T25" in n or "Release" in n for n in nomes)


def test_descobrir_exclui_pdfs_nao_relevantes():
    sessao = _sessao_mock(HTML_SEM_PDFS_RELEVANTES)
    resultado = descobrir_novos_documentos(EMPRESA_TESTE, set(), sessao=sessao)
    assert resultado == []


def test_descobrir_propaga_empresa():
    sessao = _sessao_mock(HTML_COM_PDFS)
    resultado = descobrir_novos_documentos(EMPRESA_TESTE, set(), sessao=sessao)
    for item in resultado:
        assert item["empresa"] == "MRV"


def test_descobrir_levanta_erro_em_falha_http():
    import requests

    sessao = MagicMock()
    sessao.get.side_effect = requests.exceptions.ConnectionError("timeout")
    with pytest.raises(RuntimeError, match="MRV"):
        descobrir_novos_documentos(EMPRESA_TESTE, set(), sessao=sessao)
