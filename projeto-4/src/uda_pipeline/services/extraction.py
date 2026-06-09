from __future__ import annotations

import math

from pydantic import ValidationError

from uda_pipeline.domain.schemas import ExtractedMetric, SemanticExtractionPayload
from uda_pipeline.services.llm_client import LLMClient
from uda_pipeline.storage.repository import save_extracted_metrics, get_document_by_hash, update_document_artifact, log_discovery
import json
import time


MAX_CHARS = 3000

METRIC_TERMS = (
    "lancamento",
    "lançamento",
    "vendas",
    "vso",
    "vgv",
    "repasse",
    "distrato",
    "estoque",
    "entrega",
    "unidades",
    "mcmv",
    "minha casa minha vida",
    "receita",
    "lucro",
    "ebitda",
    "margem",
)

VARIATION_TERMS = (
    "variação",
    "variacao",
    "crescimento",
    "queda",
    "aumento",
    "redução",
    "reducao",
    "vs.",
    " versus ",
    "a/a",
    "t/t",
    "yoy",
    "qoq",
)


def chunk_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    if not text:
        return []
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = []
    current_len = 0
    for p in paragraphs:
        if current_len + len(p) + 2 <= max_chars:
            current.append(p)
            current_len += len(p) + 2
        else:
            if current:
                chunks.append("\n\n".join(current))
            # if single paragraph is too big, slice it
            if len(p) > max_chars:
                parts = math.ceil(len(p) / max_chars)
                for i in range(parts):
                    start = i * max_chars
                    chunks.append(p[start : start + max_chars])
                current = []
                current_len = 0
            else:
                current = [p]
                current_len = len(p) + 2
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def semantic_chunks(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    chunks = chunk_text(text, max_chars=max_chars)
    scored_chunks: list[tuple[int, int, str]] = []
    for index, chunk in enumerate(chunks):
        normalized = chunk.lower()
        score = sum(1 for term in METRIC_TERMS if term in normalized)
        if score > 0:
            scored_chunks.append((score, index, chunk))

    if not scored_chunks:
        return chunks

    scored_chunks.sort(key=lambda item: (-item[0], item[1]))
    return [chunk for _, _, chunk in scored_chunks]


def looks_like_variation_metric(metric: ExtractedMetric) -> bool:
    name = metric.metric_name.lower()
    evidence = (metric.evidence or "").lower()
    if metric.unit == "%":
        return True
    return any(term in name or term in evidence for term in VARIATION_TERMS)


def normalize_metric(item: dict, doc: dict) -> ExtractedMetric | None:
    if item.get("year") is None and doc.get("published_year") is not None:
        item["year"] = doc["published_year"]
    if item.get("quarter") is None and doc.get("published_quarter") is not None:
        item["quarter"] = doc["published_quarter"]
    item["company"] = doc["company"]
    item["source_url"] = doc["source_url"]
    try:
        metric = ExtractedMetric(**item)
    except ValidationError:
        return None
    if looks_like_variation_metric(metric):
        return None
    return metric


def build_prompt_for_chunk(company: str, source_url: str, text_chunk: str, year: int | None, quarter: int | None) -> str:
    period_hint = ""
    if year and quarter:
        period_hint = f"O catalogo indica que o documento e referente a {quarter}T{year}."
    return (
        "Voce extrai dados absolutos de relatorios de incorporadoras para um banco relacional.\n"
        "Responda apenas JSON valido no formato: {\"metrics\": [...], \"warnings\": [...]}.\n\n"
        "Regras obrigatorias:\n"
        "- Extraia apenas valores absolutos de operacao/mercado, como VGV lancado, VGV vendido, unidades lancadas, unidades vendidas, estoque, distratos, entregas, repasses e equivalentes.\n"
        "- Ignore percentuais de variacao, crescimento, queda, YoY, QoQ, T/T, A/A e destaques de marketing.\n"
        "- Se uma linha trouxer valor absoluto e percentual, salve somente o valor absoluto.\n"
        "- Nao invente metricas, periodos ou unidades. Quando um valor estiver ausente, use null.\n"
        "- Use evidencia curta copiada do trecho recebido, com no maximo 200 caracteres.\n"
        "- O campo company deve ser exatamente o nome recebido abaixo.\n"
        "- O campo source_url deve ser exatamente a URL recebida abaixo.\n"
        "- Se o periodo estiver claro no documento, use esse periodo; caso contrario use a dica do catalogo quando existir.\n\n"
        f"Empresa: {company}\n"
        f"Source URL: {source_url}\n"
        f"{period_hint}\n\n"
        "Trecho do PDF:\n---\n"
        f"{text_chunk}\n"
        "---\n"
    )


def extract_from_document(document_hash: str) -> dict:
    doc = get_document_by_hash(document_hash)
    if not doc:
        raise RuntimeError("document not found")
    if not doc.get("extracted_text"):
        raise RuntimeError("no extracted text available for this document")

    text = doc["extracted_text"]
    chunks = semantic_chunks(text)
    client = LLMClient()
    # provide the JSON schema to the model to harden the contract
    schema = json.dumps(SemanticExtractionPayload.model_json_schema(), ensure_ascii=False)
    all_metrics: list[ExtractedMetric] = []
    for chunk in chunks:
        prompt = build_prompt_for_chunk(
            doc["company"],
            doc["source_url"],
            chunk,
            doc.get("published_year"),
            doc.get("published_quarter"),
        )
        # retry loop for robustness
        raw = None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                raw = client.extract_json(prompt, json_schema=schema)
                break
            except Exception as e:
                last_exc = e
                time.sleep(1 + attempt * 2)
        if raw is None:
            update_document_artifact(
                type("A", (), {"document_hash": document_hash, "pdf_path": doc.get("pdf_path"), "extracted_text": text, "extraction_status": "llm_error"})()
            )
            log_discovery(str(doc.get("company") or ""), str(doc.get("source_url") or ""), str(doc.get("source_url") or ""), "llm_error", str(last_exc), document_hash)
            raise RuntimeError("LLM extraction failed") from last_exc
        if isinstance(raw, list):
            raw = {"metrics": raw, "warnings": ["legacy_array_response"]}
        if not isinstance(raw, dict):
            continue
        metrics_raw = raw.get("metrics", [])
        if not isinstance(metrics_raw, list):
            continue
        for item in metrics_raw:
            if isinstance(item, dict):
                metric = normalize_metric(item, doc)
                if metric is None:
                    continue
                all_metrics.append(metric)
    # deduplicate by company, year, quarter, metric_name
    unique = {}
    for m in all_metrics:
        key = (m.company, m.year, m.quarter, m.metric_name)
        unique[key] = m
    metrics_list: list[ExtractedMetric] = list(unique.values())
    saved = save_extracted_metrics(document_hash, metrics_list)
    # update document artifact status
    update_document_artifact(
        type("A", (), {"document_hash": document_hash, "pdf_path": doc.get("pdf_path"), "extracted_text": text, "extraction_status": "extracted"})()
    )
    return {"saved_metrics": saved, "unique_found": len(metrics_list)}
