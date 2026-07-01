"""
DESCOBERTA DE PDFs POR PADRÃO HEURÍSTICO
==========================================
Por que sem CSS seletor fixo por empresa:

As páginas de RI de incorporadoras mudam de layout com frequência —
a abordagem de selecionar um `<div class="tabela-resultados">` específico
quebra silenciosamente quando o time de marketing refatora o HTML.

Aqui usamos uma heurística de dois níveis:
1. Qualquer link cujo href termine em `.pdf` é um candidato.
2. Candidatos são filtrados pela função `_parece_relevante`, que verifica
   se o texto do link (ou URL) menciona palavras-chave de resultados
   trimestrais — evita capturar PDFs de atas, prospectos, etc.

Isso sacrifica precisão máxima (pode capturar PDFs tangenciais) em favor
de robustez (não quebra com mudança de layout). Falsos positivos são
baratos: o hash SHA-256 detecta reprocessamento e a extração do LLM
classifica o `tipo_documento` — o pipeline não armazena PDFs irrelevantes.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

_PALAVRAS_RELEVANTES = re.compile(
    r"\b(pr[eé]vi[ao]|release|resultado|trimest|boletim|quarterly|"
    r"operacion|1T|2T|3T|4T|\dT\d{2})\b",
    re.IGNORECASE,
)

REQUEST_TIMEOUT = 15


def _parece_relevante(texto_link: str, href: str) -> bool:
    """Heurística: texto ou URL do link menciona termos de resultados trimestrais."""
    return bool(
        _PALAVRAS_RELEVANTES.search(texto_link)
        or _PALAVRAS_RELEVANTES.search(href)
    )


def descobrir_novos_documentos(
    empresa: dict,
    hashes_conhecidos: set[str],
    *,
    sessao: requests.Session | None = None,
) -> list[dict]:
    """Varre a URL de RI da empresa e retorna links de PDF potencialmente novos.

    Retorna uma lista de dicts com `url`, `nome` e `empresa` — não baixa
    o PDF ainda (isso é responsabilidade do `pipeline.py`).

    Args:
        empresa: Entrada de `companies.EMPRESAS` (dict com nome, ticker, url_ri).
        hashes_conhecidos: Conjunto de hashes SHA-256 já no banco (para dedup).
        sessao: Session do requests; cria uma nova se omitido (útil em testes).
    """
    if sessao is None:
        sessao = requests.Session()
        sessao.headers["User-Agent"] = (
            "Mozilla/5.0 (compatible; UDA-Pipeline/1.0; +https://github.com)"
        )

    try:
        resposta = sessao.get(empresa["url_ri"], timeout=REQUEST_TIMEOUT)
        resposta.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Falha ao acessar RI de {empresa['nome']}: {exc}"
        ) from exc

    soup = BeautifulSoup(resposta.text, "html.parser")
    base_url = f"{urlparse(empresa['url_ri']).scheme}://{urlparse(empresa['url_ri']).netloc}"

    novos: list[dict] = []
    for tag in soup.find_all("a", href=True):
        href: str = tag["href"]
        if not href.lower().endswith(".pdf"):
            continue
        texto = tag.get_text(strip=True)
        if not _parece_relevante(texto, href):
            continue

        url_absoluta = urljoin(base_url, href)
        novos.append({"url": url_absoluta, "nome": texto or url_absoluta, "empresa": empresa["nome"]})

    return novos


def baixar_pdf(url: str, *, sessao: requests.Session | None = None) -> bytes:
    """Baixa o conteúdo binário de um PDF a partir de uma URL."""
    if sessao is None:
        sessao = requests.Session()

    resposta = sessao.get(url, timeout=REQUEST_TIMEOUT)
    resposta.raise_for_status()
    return resposta.content
