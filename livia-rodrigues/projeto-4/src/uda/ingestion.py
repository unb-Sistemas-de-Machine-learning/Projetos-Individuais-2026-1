"""Camada A — Ingestão orientada a eventos (gatilho + idempotência).

Estratégia de gatilho adotada: **Polling/CronJob** das páginas de Central de
Resultados (RI). É a opção mais resiliente para o cenário: nem todas as
incorporadoras expõem RSS/Webhook, e um polling diário (config `poll_interval_seconds`)
não sobrecarrega os servidores — ver ADR-002.

Fluxo:
  1. Para cada fonte em config/sources.yaml, varre `results_url` e coleta links de
     PDF que casem com `pdf_match`.
  2. Baixa o conteúdo, calcula o SHA-256 e consulta o Catálogo.
  3. Só os PDFs INÉDITOS viram `DiscoveredDoc` e seguem para o processamento — os
     já vistos são ignorados (idempotência), evitando custo de API.

Fontes locais (`local_sources`) permitem rodar offline/em CI sem acesso à rede.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional
from urllib.parse import urljoin

import yaml

from .catalog import Catalog, sha256_bytes
from .config import SETTINGS


@dataclass
class DiscoveredDoc:
    """Um PDF inédito pronto para entrar no processamento."""

    empresa: Optional[str]
    source_url: str          # linhagem: de onde veio
    content: bytes
    doc_hash: str
    local_path: Optional[str] = None


@dataclass
class SourcesConfig:
    defaults: dict = field(default_factory=dict)
    sources: list[dict] = field(default_factory=list)
    local_sources: list[dict] = field(default_factory=list)


def load_sources(path: Optional[Path] = None) -> SourcesConfig:
    cfg_path = Path(path or SETTINGS.sources_path)
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return SourcesConfig(
        defaults=data.get("defaults", {}),
        sources=data.get("sources", []),
        local_sources=data.get("local_sources", []),
    )


def _normalize(text: str) -> str:
    """Minúsculas, sem acento e com separadores (- _ . /) virando espaço.

    Faz 'Prévia-Operacional_3T25.pdf' e 'prévia operacional' colapsarem na mesma
    forma — robustez de matching contra variações de nomenclatura dos sites de RI.
    """
    nfkd = unicodedata.normalize("NFKD", text)
    no_accent = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[\s\-_./]+", " ", no_accent.lower()).strip()


def _matches(text: str, patterns: list[str]) -> bool:
    norm = _normalize(text)
    return any(_normalize(p) in norm for p in patterns)


def find_pdf_links(html: str, base_url: str, patterns: list[str]) -> list[str]:
    """Extrai links de PDF de uma página de RI que batam com os padrões.

    Considera tanto o href quanto o texto do link (as Centrais costumam rotular
    'Prévia Operacional 3T25' com href genérico).
    """
    from bs4 import BeautifulSoup  # import tardio: dependência só usada no modo web

    soup = BeautifulSoup(html, "html.parser")
    found: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        label = a.get_text(" ", strip=True)
        is_pdf = href.lower().endswith(".pdf") or ".pdf" in href.lower()
        if is_pdf and (_matches(href, patterns) or _matches(label, patterns)):
            found.append(urljoin(base_url, href))
    # remove duplicados preservando ordem
    return list(dict.fromkeys(found))


def _http_get(url: str, defaults: dict, *, as_bytes: bool):
    import requests  # import tardio

    headers = {"User-Agent": defaults.get("user_agent", "uda-bot/1.0")}
    timeout = defaults.get("request_timeout_seconds", 30)
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return resp.content if as_bytes else resp.text


def discover_web(cfg: SourcesConfig, catalog: Catalog) -> Iterator[DiscoveredDoc]:
    """Varre as Centrais de Resultados e produz PDFs inéditos (idempotente)."""
    for src in cfg.sources:
        empresa = src.get("empresa")
        results_url = src["results_url"]
        patterns = src.get("pdf_match", [".pdf"])
        try:
            html = _http_get(results_url, cfg.defaults, as_bytes=False)
        except Exception as exc:  # rede instável não derruba o pipeline inteiro
            print(f"[ingestion] falha ao varrer {empresa} ({results_url}): {exc}")
            continue
        for pdf_url in find_pdf_links(html, results_url, patterns):
            try:
                content = _http_get(pdf_url, cfg.defaults, as_bytes=True)
            except Exception as exc:
                print(f"[ingestion] falha ao baixar {pdf_url}: {exc}")
                continue
            doc_hash = sha256_bytes(content)
            if catalog.document_exists(doc_hash):
                continue  # idempotência: já processado, ignora antes do LLM
            yield DiscoveredDoc(empresa, pdf_url, content, doc_hash)


def discover_local(cfg: SourcesConfig, catalog: Catalog) -> Iterator[DiscoveredDoc]:
    """Trata arquivos locais como PDFs recém-publicados (modo offline/CI)."""
    base = SETTINGS.sources_path.parent
    for src in cfg.local_sources:
        path = (base / src["path"]).resolve()
        if not path.exists():
            print(f"[ingestion] fonte local inexistente: {path}")
            continue
        content = path.read_bytes()
        doc_hash = sha256_bytes(content)
        if catalog.document_exists(doc_hash):
            continue
        yield DiscoveredDoc(
            empresa=src.get("empresa"),
            source_url=src.get("source_url", path.as_uri()),
            content=content,
            doc_hash=doc_hash,
            local_path=str(path),
        )


def discover_new_documents(
    catalog: Catalog,
    *,
    include_web: bool = True,
    include_local: bool = True,
    sources_path: Optional[Path] = None,
) -> list[DiscoveredDoc]:
    """Ponto de entrada do gatilho: retorna todos os PDFs inéditos a processar."""
    cfg = load_sources(sources_path)
    docs: list[DiscoveredDoc] = []
    if include_local:
        docs.extend(discover_local(cfg, catalog))
    if include_web:
        docs.extend(discover_web(cfg, catalog))
    return docs
