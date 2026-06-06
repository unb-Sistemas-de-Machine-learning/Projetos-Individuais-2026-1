"""Parser de PDF: extrai texto página a página usando PyMuPDF (fitz)."""
import logging
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


@dataclass
class TextoPagina:
    numero_pagina: int
    texto: str


def parse_pdf(caminho: Path) -> list[TextoPagina]:
    paginas: list[TextoPagina] = []
    try:
        doc = fitz.open(str(caminho))
    except Exception as exc:
        logger.error("Não foi possível abrir o PDF %s: %s", caminho, exc)
        return paginas
    for i, pagina in enumerate(doc, start=1):
        texto = pagina.get_text("text")
        paginas.append(TextoPagina(numero_pagina=i, texto=texto or ""))
    doc.close()
    logger.debug("Extraídas %d páginas de %s", len(paginas), caminho.name)
    return paginas
