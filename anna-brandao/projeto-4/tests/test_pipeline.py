"""
test_pipeline.py — Testes do Pipeline UDA
==========================================
Testa os componentes principais sem necessidade de chave de API.

Rodar:
    pytest tests/ -v
"""

import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from src.catalog import DataCatalog
from src.models import DadosOperacionais, ExtractionResult


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def catalog(tmp_path):
    """Catálogo com banco SQLite temporário."""
    db_path = str(tmp_path / "test.db")
    return DataCatalog(db_path=db_path)


def make_dado(**kwargs) -> DadosOperacionais:
    """Cria um DadosOperacionais com valores padrão para testes."""
    defaults = dict(
        empresa="MRV",
        ano=2025,
        trimestre=3,
        lancamentos_unidades=7200,
        lancamentos_vgv_mi=2100.5,
        vendas_unidades=6800,
        vendas_vgv_mi=1950.0,
        entregas_unidades=5500,
        estoque_unidades=None,
        estoque_vgv_mi=None,
        source_pdf_url="https://ri.mrv.com.br/3T25.pdf",
        source_pdf_hash="abc123" * 10,
        extracted_at=datetime.utcnow(),
    )
    defaults.update(kwargs)
    return DadosOperacionais(**defaults)


# ---------------------------------------------------------------------------
# Testes de Contrato Semântico (models.py)
# ---------------------------------------------------------------------------

class TestContratoSemantico:

    def test_dados_validos(self):
        dado = make_dado()
        assert dado.empresa == "MRV"
        assert dado.ano == 2025
        assert dado.trimestre == 3

    def test_trimestre_invalido(self):
        with pytest.raises(Exception):
            make_dado(trimestre=5)

    def test_trimestre_zero(self):
        with pytest.raises(Exception):
            make_dado(trimestre=0)

    def test_ano_invalido(self):
        with pytest.raises(Exception):
            make_dado(ano=1990)

    def test_empresa_vazia(self):
        with pytest.raises(Exception):
            make_dado(empresa="")

    def test_vgv_absurdo_detectado(self):
        """Valores de VGV > R$500bi devem falhar — detecta alucinação de unidade."""
        with pytest.raises(Exception):
            make_dado(lancamentos_vgv_mi=1_000_000.0)

    def test_campos_nulos_aceitos(self):
        """Campos ausentes devem aceitar null sem erro."""
        dado = make_dado(
            lancamentos_unidades=None,
            lancamentos_vgv_mi=None,
            vendas_unidades=None,
            vendas_vgv_mi=None,
            entregas_unidades=None,
        )
        assert dado.lancamentos_unidades is None

    def test_extraction_result_multiplos_registros(self):
        result = ExtractionResult(
            registros=[
                make_dado(empresa="MRV", trimestre=3),
                make_dado(empresa="Direcional", trimestre=3),
            ],
            observacoes="Documento consolidado com dados de duas empresas.",
        )
        assert len(result.registros) == 2


# ---------------------------------------------------------------------------
# Testes de Catálogo e Idempotência (catalog.py)
# ---------------------------------------------------------------------------

class TestCatalogo:

    def test_hash_bytes_deterministico(self, catalog):
        content = b"conteudo-de-teste"
        h1 = catalog.hash_bytes(content)
        h2 = catalog.hash_bytes(content)
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex

    def test_hash_url(self, catalog):
        h = catalog.hash_url("https://example.com/doc.pdf")
        assert len(h) == 64

    def test_registrar_e_verificar_pdf(self, catalog):
        sha = "a" * 64
        catalog.registrar_pdf(sha, "https://test.com/doc.pdf", "MRV")
        # Ainda não processado
        assert not catalog.ja_processado(sha)

    def test_marcar_processado(self, catalog):
        sha = "b" * 64
        catalog.registrar_pdf(sha, "https://test.com/doc2.pdf", "Tenda")
        catalog.marcar_processado(sha)
        assert catalog.ja_processado(sha)

    def test_idempotencia_registro_duplicado(self, catalog):
        sha = "c" * 64
        catalog.registrar_pdf(sha, "https://test.com/doc3.pdf", "Direcional")
        # Segunda chamada não deve levantar exceção
        catalog.registrar_pdf(sha, "https://test.com/doc3.pdf", "Direcional")

    def test_salvar_registros(self, catalog):
        dados = [make_dado(source_pdf_hash="d" * 64)]
        salvos = catalog.salvar_registros(dados)
        assert salvos == 1

    def test_salvar_registros_sem_duplicata(self, catalog):
        dados = [make_dado(source_pdf_hash="e" * 64)]
        catalog.salvar_registros(dados)
        # Segunda inserção idêntica → deve ser ignorada
        salvos = catalog.salvar_registros(dados)
        assert salvos == 0

    def test_consultar_por_empresa(self, catalog):
        catalog.salvar_registros([make_dado(empresa="MRV", source_pdf_hash="f" * 64)])
        catalog.salvar_registros([make_dado(empresa="Tenda", trimestre=2, source_pdf_hash="g" * 64)])

        resultado = catalog.consultar(empresa="MRV")
        assert all(r.empresa == "MRV" for r in resultado)

    def test_consultar_por_ano_trimestre(self, catalog):
        catalog.salvar_registros([make_dado(ano=2025, trimestre=3, source_pdf_hash="h" * 64)])
        catalog.salvar_registros([make_dado(ano=2024, trimestre=1, source_pdf_hash="i" * 64)])

        resultado = catalog.consultar(ano=2025, trimestre=3)
        assert all(r.ano == 2025 and r.trimestre == 3 for r in resultado)

    def test_marcar_erro(self, catalog):
        sha = "j" * 64
        catalog.registrar_pdf(sha, "https://test.com/err.pdf", "MRV")
        catalog.marcar_erro(sha, "Timeout ao baixar")
        assert not catalog.ja_processado(sha)
        entradas = catalog.listar_catalogo()
        erros = [e for e in entradas if e.status == "erro"]
        assert len(erros) == 1
        assert "Timeout" in erros[0].erro_msg
