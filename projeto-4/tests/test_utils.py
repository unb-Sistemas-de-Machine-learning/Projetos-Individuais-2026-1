from __future__ import annotations

from uda_pipeline.services.fingerprint import build_document_hash
from uda_pipeline.services.extraction import chunk_text, normalize_metric, semantic_chunks
from uda_pipeline.services.heuristic_extractor import parse_number
from uda_pipeline.collectors.ri import discover_pdf_urls, infer_period


def test_build_document_hash_stable():
    url = "https://example.com/report.pdf"
    h1 = build_document_hash(url)
    h2 = build_document_hash(url)
    assert h1 == h2


def test_chunk_text_splits():
    text = "Para\n\nPrimeiro paragrafo." + (" longo" * 1000) + "\n\nSegundo paragrafo"
    chunks = chunk_text(text, max_chars=500)
    assert len(chunks) >= 2


def test_semantic_chunks_prioritizes_metric_terms():
    text = "Mensagem institucional sem numeros.\n\nVendas liquidas e VGV lancado somaram 123 no trimestre."
    chunks = semantic_chunks(text, max_chars=80)
    assert "VGV" in chunks[0]


def test_infer_period_common_ri_formats():
    assert infer_period("Previa Operacional 3T25") == (2025, 3)
    assert infer_period("resultado_1T2026.pdf") == (2026, 1)
    assert infer_period("2025 4T release") == (2025, 4)


def test_discover_pdf_urls_prefers_operational_previews():
    html = """
    <a href="/docs/release-1T26.pdf">Earnings Release 1T26</a>
    <a href="/docs/previa-operacional-1T26.pdf">Previa Operacional 1T26</a>
    """
    result = discover_pdf_urls("MRV", "https://ri.example.com/resultados/", html)
    assert len(result.pdf_links) == 1
    assert result.pdf_links[0].published_year == 2026
    assert result.pdf_links[0].published_quarter == 1


def test_parse_number_various():
    # implementation treats comma as decimal separator when present
    assert parse_number("1,234")[0] == 1.234
    assert parse_number("1.234,56")[0] == 1234.56
    assert parse_number("12%")[1] == "%"


def test_normalize_metric_rejects_percentage_variations():
    doc = {
        "company": "MRV",
        "source_url": "https://example.com/previa.pdf",
        "published_year": 2026,
        "published_quarter": 1,
    }
    metric = normalize_metric(
        {
            "metric_name": "Crescimento das vendas",
            "value": 12.5,
            "unit": "%",
            "evidence": "Vendas cresceram 12,5% a/a",
        },
        doc,
    )
    assert metric is None


def test_llm_client_requires_api_key(monkeypatch):
    # ensure OPENAI_API_KEY not set
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from uda_pipeline.services.llm_client import LLMClient

    try:
        LLMClient()
    except RuntimeError:
        return
    # if no error, fail
    assert False, "LLMClient did not raise when OPENAI_API_KEY missing"
