"""Idempotência (não reprocessar o mesmo PDF) e linhagem no catálogo."""
from src.uda.catalog import Catalog, sha256_bytes
from src.uda.contracts import ConjunturaRecord, MetricasOperacionais


def test_document_exists_idempotencia(tmp_catalog):
    with Catalog() as cat:
        h = sha256_bytes(b"conteudo-pdf")
        assert cat.document_exists(h) is False
        cat.register_document(h, "http://ri/x.pdf", "MRV", None, "2026-06-08T00:00:00")
        assert cat.document_exists(h) is True
        # registrar de novo é no-op (INSERT OR IGNORE) — não duplica
        cat.register_document(h, "http://ri/x.pdf", "MRV", None, "2026-06-08T00:00:00")
        assert len(cat.documents()) == 1


def test_linhagem_preserva_source_url(tmp_catalog):
    with Catalog() as cat:
        h = sha256_bytes(b"pdf-2")
        cat.register_document(h, "http://ri/previa.pdf", "Cury", "/tmp/p.pdf", "2026-06-08T00:00:00")
        rec = ConjunturaRecord(
            empresa="Cury", ano=2025, trimestre=3,
            metricas=MetricasOperacionais(lancamentos_vgv_brl=1.0e9),
        )
        cat.save_records(h, [rec], "2026-06-08T00:01:00", "offline")
        rows = cat.query_conjuntura(empresa="Cury")
        assert rows[0]["linhagem"]["source_url"] == "http://ri/previa.pdf"
        assert rows[0]["linhagem"]["doc_hash"] == h


def test_filtros_por_periodo(tmp_catalog):
    with Catalog() as cat:
        h = sha256_bytes(b"pdf-3")
        cat.register_document(h, "http://ri/y.pdf", "MRV", None, "2026-06-08T00:00:00")
        cat.save_records(h, [
            ConjunturaRecord(empresa="MRV", ano=2025, trimestre=3),
            ConjunturaRecord(empresa="MRV", ano=2025, trimestre=2),
        ], "2026-06-08T00:01:00", "offline")
        assert len(cat.query_conjuntura(empresa="MRV")) == 2
        assert len(cat.query_conjuntura(empresa="MRV", trimestre=3)) == 1
        assert len(cat.query_conjuntura(ano=2024)) == 0
