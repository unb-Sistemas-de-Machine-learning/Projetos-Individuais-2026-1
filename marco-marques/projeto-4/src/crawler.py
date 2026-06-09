"""Crawler de portais de RI e utilitários de download."""

import hashlib
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import requests

logger = logging.getLogger(__name__)


@dataclass
class ConfigEmpresa:
    nome: str
    url_ri: str
    palavras_chave_pdf: List[str] = field(default_factory=list)


EMPRESAS = [
    ConfigEmpresa(
        nome="MRV",
        url_ri="https://ri.mrv.com.br/central-de-resultados",
        palavras_chave_pdf=["prévia", "previa", "operacional", "resultado", "trimestral"],
    ),
    ConfigEmpresa(
        nome="Cury",
        url_ri="https://ri.construtorascury.com.br/resultados-e-comunicados/central-de-resultados",
        palavras_chave_pdf=["prévia", "previa", "operacional", "resultado"],
    ),
    ConfigEmpresa(
        nome="Tenda",
        url_ri="https://ri.tendaconstrutora.com.br/central-de-resultados",
        palavras_chave_pdf=["prévia", "previa", "operacional", "resultado"],
    ),
    ConfigEmpresa(
        nome="Plano e Plano",
        url_ri="https://ri.planoeplano.com.br/central-de-resultados",
        palavras_chave_pdf=["prévia", "previa", "operacional", "resultado"],
    ),
    ConfigEmpresa(
        nome="Direcional",
        url_ri="https://ri.direcional.com.br/central-de-resultados",
        palavras_chave_pdf=["prévia", "previa", "operacional", "resultado"],
    ),
    ConfigEmpresa(
        nome="Pacaembu",
        url_ri="https://ri.pacaembuconstrucoes.com.br/resultados",
        palavras_chave_pdf=["prévia", "previa", "operacional", "resultado"],
    ),
]

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; BoletimBot/1.0; +https://github.com)"}


def encontrar_links_pdf(empresa: ConfigEmpresa, timeout: int = 15) -> List[str]:
    """Scrape a página de RI e retorna URLs de PDFs operacionais."""
    try:
        resp = requests.get(empresa.url_ri, headers=_HEADERS, timeout=timeout)
        resp.raise_for_status()
    except Exception as exc:
        logger.warning(f"[{empresa.nome}] Erro ao acessar {empresa.url_ri}: {exc}")
        return []

    links = re.findall(r'href=["\']([^"\']*\.pdf[^"\']*)["\']', resp.text, re.IGNORECASE)
    relevantes = []
    for link in links:
        if any(kw.lower() in link.lower() for kw in empresa.palavras_chave_pdf):
            url = link if link.startswith("http") else urljoin(empresa.url_ri, link)
            relevantes.append(url)

    return list(set(relevantes))


def baixar_pdf(url: str, diretorio: Path, timeout: int = 30) -> Optional[Path]:
    """Baixa um PDF para `diretorio`. Retorna o caminho ou None em caso de falha."""
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout, stream=True)
        resp.raise_for_status()
        nome = Path(urlparse(url).path).name or f"doc_{hashlib.md5(url.encode()).hexdigest()[:8]}.pdf"
        if not nome.endswith(".pdf"):
            nome += ".pdf"
        caminho = diretorio / nome
        with open(caminho, "wb") as f:
            for chunk in resp.iter_content(65536):
                f.write(chunk)
        return caminho
    except Exception as exc:
        logger.error(f"Erro ao baixar {url}: {exc}")
        return None


def inferir_periodo(nome_arquivo: str) -> Tuple[str, int]:
    """Tenta extrair trimestre e ano do nome do arquivo. Ex: 'previa_3T25' → ('3T', 2025)."""
    from datetime import datetime

    # Padrão: 3T25, 3T2025, 1t24 ...
    m = re.search(r'(\d)[Tt](\d{2,4})', nome_arquivo)
    if m:
        tri = m.group(1)
        ano_s = m.group(2)
        ano = 2000 + int(ano_s) if len(ano_s) == 2 else int(ano_s)
        return f"{tri}T", ano

    # Padrão: 2025_3T ...
    m = re.search(r'(\d{4})[_\-](\d)[Tt]', nome_arquivo)
    if m:
        return f"{m.group(2)}T", int(m.group(1))

    now = datetime.now()
    tri_atual = (now.month - 1) // 3 + 1
    return f"{tri_atual}T", now.year
