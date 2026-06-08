"""Teste end-to-end: ingestão -> extração -> catálogo -> API REST."""
from src.uda.catalog import Catalog, sha256_bytes
from src.uda.ingestion import DiscoveredDoc
from src.uda.pipeline import process_document


def test_e2e_processa_e_serve_via_api(tmp_catalog, pdf_slides):
    content = pdf_slides
    doc = DiscoveredDoc(
        empresa="Tenda",
        source_url="https://ri.tenda.com/previa-1t26.pdf",
        content=content,
        doc_hash=sha256_bytes(content),
    )
    with Catalog() as cat:
        res = process_document(cat, doc)
        assert res.status == "processed"
        assert res.n_records == 1

    # A API (mesmo catálogo temporário) deve servir o dado com linhagem.
    from fastapi.testclient import TestClient
    from src.api.app import app

    client = TestClient(app)
    body = client.get("/api/conjuntura", params={"empresa": "Tenda", "ano": 2026, "trimestre": 1}).json()
    assert body["total"] == 1
    reg = body["registros"][0]
    assert reg["metricas"]["lancamentos_vgv_brl"] == 1_500_000_000
    assert reg["linhagem"]["source_url"] == "https://ri.tenda.com/previa-1t26.pdf"


def test_api_filtro_sem_resultado(tmp_catalog):
    from fastapi.testclient import TestClient
    from src.api.app import app

    client = TestClient(app)
    body = client.get("/api/conjuntura", params={"empresa": "Inexistente"}).json()
    assert body["total"] == 0
    assert body["registros"] == []
