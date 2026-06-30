import fitz  # PyMuPDF
from dataclasses import dataclass, field


@dataclass
class PaginaPDF:
    numero: int
    texto: str
    imagem_png: bytes = field(default=b"", repr=False)  # bytes PNG da página renderizada


def extrair_paginas(caminho_pdf: str) -> list[PaginaPDF]:
    """Extrai texto e imagem de cada página. Retorna apenas páginas com conteúdo numérico."""
    doc = fitz.open(caminho_pdf)
    paginas = _extrair_de_doc(doc)
    doc.close()
    return paginas


def extrair_paginas_de_bytes(dados: bytes) -> list[PaginaPDF]:
    """Mesma extração, mas a partir de bytes (PDF baixado via HTTP)."""
    doc = fitz.open(stream=dados, filetype="pdf")
    paginas = _extrair_de_doc(doc)
    doc.close()
    return paginas


def _extrair_de_doc(doc) -> list[PaginaPDF]:
    paginas = []
    for i, pagina in enumerate(doc):
        texto = pagina.get_text()
        if _pagina_tem_dados(texto):
            pix = pagina.get_pixmap(dpi=150)
            paginas.append(PaginaPDF(
                numero=i + 1,
                texto=texto,
                imagem_png=pix.tobytes("png"),
            ))
    return paginas


def _pagina_tem_dados(texto: str) -> bool:
    """Heurística: página com menos de 3 dígitos provavelmente é capa, índice ou créditos."""
    digitos = sum(1 for c in texto if c.isdigit())
    return digitos >= 3
