"""
Testa o contrato semântico Pydantic — as regras de aceite e rejeição.
"""
import pytest
from pydantic import ValidationError
from app.pipeline.contracts import PreviewOperacional, Trimestre

BASE = {
    "empresa": "MRV",
    "ano": 2025,
    "trimestre": "3T",
    "vendas_contratadas": 2100000.0,
    "unidades_vendidas": 8500,
    "fonte_url": "https://ri.mrv.com.br/relatorio.pdf",
    "data_coleta": "2026-06-29T10:00:00Z",
    "hash_documento": "abc123",
}


def test_contrato_valido():
    p = PreviewOperacional(**BASE)
    assert p.empresa == "MRV"
    assert p.trimestre == Trimestre.T3


def test_contrato_aceita_metricas_parcialmente_nulas():
    dados = {**BASE, "unidades_vendidas": None, "lancamentos_valor": None}
    p = PreviewOperacional(**dados)
    assert p.unidades_vendidas is None


def test_contrato_marca_dados_incompletos_quando_todas_metricas_nulas():
    # documentos que só têm percentuais (ex: Boletim) são aceitos mas marcados como incompletos
    dados = {
        **BASE,
        "vendas_contratadas": None,
        "unidades_vendidas": None,
        "lancamentos_valor": None,
        "unidades_lancadas": None,
        "estoque_valor": None,
        "unidades_estoque": None,
    }
    p = PreviewOperacional(**dados)
    assert p.dados_incompletos is True


def test_contrato_rejeita_valor_monetario_negativo():
    with pytest.raises(ValidationError, match="negativo"):
        PreviewOperacional(**{**BASE, "vendas_contratadas": -500.0})


def test_contrato_rejeita_trimestre_invalido():
    with pytest.raises(ValidationError):
        PreviewOperacional(**{**BASE, "trimestre": "5T"})


def test_contrato_rejeita_empresa_ausente():
    dados = {k: v for k, v in BASE.items() if k != "empresa"}
    with pytest.raises(ValidationError):
        PreviewOperacional(**dados)
