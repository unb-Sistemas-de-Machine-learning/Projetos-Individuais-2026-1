"""
CHUNKING FULL-SCAN E SEMÂNTICO
================================
Por que duas estratégias de leitura, não uma só:

1. Relatórios estruturados em tabela (boletins trimestrais "clássicos")
   costumam ter poucas páginas e alta densidade de texto extraível —
   enviar o documento inteiro como um único chunk ("full-scan") preserva
   o contexto entre tabelas que se referenciam (ex: uma nota de rodapé
   na última página pode explicar uma coluna da tabela na primeira).

2. Apresentações de investidores em formato slide têm muitas mais
   páginas, texto espalhado em poucas palavras por página e,
   frequentemente, dados embutidos em imagens/gráficos sem texto
   extraível. Enviar tudo de uma vez nesse caso desperdiça tokens com
   páginas vazias — o chunking semântico descarta páginas de baixa
   densidade textual do chunk principal e as sinaliza para o fallback
   de imagem (ver `paginas_para_fallback_imagem`, usado pelo próximo
   módulo, `llm_extractor.py`).

A escolha entre as duas estratégias é automática, baseada apenas no
número de páginas (ver `escolher_estrategia`) — não há configuração
manual por incorporadora, de propósito: o objetivo é o pipeline se
adaptar a qualquer layout novo sem precisar de código por empresa.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import pymupdf  # fitz

LIMIAR_DENSIDADE_BAIXA = 200
"""Caracteres por página; abaixo disso, a página é candidata ao fallback de imagem."""

LIMIAR_PAGINAS_FULL_SCAN = 8
"""Documentos com até este número de páginas vão inteiros num único chunk."""


class EstrategiaChunking(str, Enum):
    FULL_SCAN = "full_scan"
    CHUNKING_SEMANTICO = "chunking_semantico"


@dataclass
class PaginaExtraida:
    numero: int  # 1-indexado, para casar com `pagina_fonte` do contrato (schema.py)
    texto: str

    @property
    def densidade_baixa(self) -> bool:
        return len(self.texto.strip()) < LIMIAR_DENSIDADE_BAIXA


def extrair_paginas(caminho_pdf: str) -> list[PaginaExtraida]:
    """Extrai o texto de cada página de um PDF, numerada a partir de 1."""
    paginas = []
    with pymupdf.open(caminho_pdf) as documento:
        for indice, pagina in enumerate(documento):
            paginas.append(PaginaExtraida(numero=indice + 1, texto=pagina.get_text()))
    return paginas


def escolher_estrategia(paginas: list[PaginaExtraida]) -> EstrategiaChunking:
    """Decide a estratégia de leitura com base no tamanho do documento.

    Documentos curtos (≤ `LIMIAR_PAGINAS_FULL_SCAN`) vão inteiros num
    único chunk para preservar referências cruzadas entre páginas;
    documentos longos são divididos semanticamente para não desperdiçar
    tokens com páginas de baixa densidade textual.
    """
    if len(paginas) <= LIMIAR_PAGINAS_FULL_SCAN:
        return EstrategiaChunking.FULL_SCAN
    return EstrategiaChunking.CHUNKING_SEMANTICO


def montar_chunks(paginas: list[PaginaExtraida]) -> list[str]:
    """Agrupa páginas em chunks de texto, conforme a estratégia escolhida."""
    estrategia = escolher_estrategia(paginas)
    if estrategia is EstrategiaChunking.FULL_SCAN:
        return ["\n\n".join(p.texto for p in paginas)]
    return [p.texto for p in paginas if not p.densidade_baixa]


def paginas_para_fallback_imagem(paginas: list[PaginaExtraida]) -> list[int]:
    """Retorna os números das páginas com densidade de texto baixa.

    Essas páginas são candidatas ao fallback multimodal (renderizar
    como imagem e enviar ao LLM) em vez de extração textual pura, já
    que o texto extraível sozinho não é suficiente — ver
    `llm_extractor.py` (próximo módulo) e ADR-0004 (a documentar).
    """
    return [p.numero for p in paginas if p.densidade_baixa]
