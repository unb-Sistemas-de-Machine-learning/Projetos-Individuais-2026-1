from __future__ import annotations

import re

from uda_pipeline.domain.schemas import ExtractedMetric
from uda_pipeline.storage.repository import get_document_by_hash, save_extracted_metrics


NUMBER_RE = re.compile(r"([-+]?[0-9]{1,3}(?:[.,][0-9]{3})*(?:[.,][0-9]+)?%?)")


def parse_number(token: str) -> tuple[float | None, str | None]:
    token = token.replace("\u00A0", "").strip()
    unit = None
    if token.endswith("%"):
        unit = "%"
        token = token[:-1]
    token = token.replace(".", "").replace(",", ".") if token.count(",") > 0 else token
    try:
        val = float(token)
        return val, unit
    except Exception:
        return None, unit


def heuristic_extract(document_hash: str, max_metrics: int = 50) -> dict:
    doc = get_document_by_hash(document_hash)
    if not doc:
        raise RuntimeError("document not found")
    text = doc.get("extracted_text") or ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    metrics: list[ExtractedMetric] = []
    seen = 0
    for i, line in enumerate(lines):
        for m in NUMBER_RE.finditer(line):
            token = m.group(1)
            value, unit = parse_number(token)
            # build a short evidence snippet
            evidence = line[:200]
            metric_name = "unknown_metric"
            # try to get context from previous line
            if i > 0:
                prev = lines[i - 1]
                metric_name = prev[:50]
            else:
                metric_name = line[:50]

            metric = ExtractedMetric(
                company=str(doc.get("company") or ""),
                year=int(doc.get("published_year") or 0),
                quarter=int(doc.get("published_quarter") or 1),
                metric_name=metric_name,
                value=value,
                unit=unit,
                source_url=str(doc.get("source_url") or ""),
                evidence=evidence,
            )
            metrics.append(metric)
            seen += 1
            if seen >= max_metrics:
                break
        if seen >= max_metrics:
            break

    saved = save_extracted_metrics(document_hash, metrics)
    return {"found": len(metrics), "saved": saved}
