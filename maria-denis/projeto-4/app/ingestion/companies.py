"""
CADASTRO DE EMPRESAS MONITORADAS
==================================
Lista estática das incorporadoras de baixa renda / habitação popular
cujos relatórios de resultados o pipeline monitora. Mantida aqui (não
em banco) porque muda raramente — um PR é suficiente para adicionar ou
remover uma empresa.

Cada entrada segue a estrutura:
- nome: razão social comercial curta (usada no campo `empresa` do schema)
- ticker: código de negociação na B3 (None se não listada)
- url_ri: página de Relações com Investidores onde os PDFs são
  publicados; o scraper varre esta URL em busca de links .pdf
"""

from __future__ import annotations

EMPRESAS: list[dict] = [
    {
        "nome": "MRV",
        "ticker": "MRVE3",
        "url_ri": "https://ri.mrv.com.br/informacoes-financeiras/central-de-resultados",
    },
    {
        "nome": "Direcional",
        "ticker": "DIRR3",
        "url_ri": "https://ri.direcional.com.br/informacoes-financeiras/central-de-resultados",
    },
    {
        "nome": "Tenda",
        "ticker": "TEND3",
        "url_ri": "https://ri.tendaconstrutora.com.br/informacoes-financeiras/central-de-resultados",
    },
    {
        "nome": "Cury",
        "ticker": "CURY3",
        "url_ri": "https://ir.cury.com.br/informacoes-financeiras/central-de-resultados",
    },
    {
        "nome": "Plano & Plano",
        "ticker": "PLPL3",
        "url_ri": "https://ri.planoeaplano.com.br/informacoes-financeiras/central-de-resultados",
    },
    {
        "nome": "Cyrela",
        "ticker": "CYRE3",
        "url_ri": "https://ri.cyrela.com.br/informacoes-financeiras/central-de-resultados",
    },
]
