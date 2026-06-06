"""Chunker: divide textos de páginas em blocos de até MAX_CHARS caracteres."""
from dataclasses import dataclass

from app.processing.pdf_parser import TextoPagina

MAX_CHARS = 2_000


@dataclass
class Chunk:
    page_number: int
    text: str


def chunk_pages(paginas: list[TextoPagina]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for pagina in paginas:
        texto = pagina.texto.strip()
        if not texto:
            continue
        if len(texto) <= MAX_CHARS:
            chunks.append(Chunk(page_number=pagina.numero_pagina, text=texto))
            continue
        linhas = texto.splitlines(keepends=True)
        bloco = ""
        for linha in linhas:
            if len(bloco) + len(linha) > MAX_CHARS and bloco:
                chunks.append(Chunk(page_number=pagina.numero_pagina, text=bloco.strip()))
                bloco = ""
            bloco += linha
        if bloco.strip():
            chunks.append(Chunk(page_number=pagina.numero_pagina, text=bloco.strip()))
    return chunks
