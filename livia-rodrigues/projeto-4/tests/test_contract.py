"""Testes do Contrato Semântico — a blindagem do banco."""
import pytest
from pydantic import ValidationError

from src.uda.contracts import ConjunturaRecord, MetricasOperacionais


def test_normaliza_empresa():
    assert ConjunturaRecord(empresa="mrv", ano=2025, trimestre=3).empresa == "MRV"
    assert ConjunturaRecord(empresa="plano e plano", ano=2025, trimestre=3).empresa == "Plano & Plano"


def test_periodo_label():
    r = ConjunturaRecord(empresa="Cury", ano=2026, trimestre=1)
    assert r.periodo == "1T2026"


@pytest.mark.parametrize("tri", [0, 5, 13])
def test_trimestre_invalido_rejeitado(tri):
    with pytest.raises(ValidationError):
        ConjunturaRecord(empresa="MRV", ano=2025, trimestre=tri)


def test_vgv_negativo_rejeitado():
    with pytest.raises(ValidationError):
        MetricasOperacionais(lancamentos_vgv_brl=-1.0)


def test_vso_fora_de_faixa_rejeitado():
    with pytest.raises(ValidationError):
        MetricasOperacionais(vso_percent=150)


def test_campo_alucinado_rejeitado():
    # extra="forbid" barra qualquer campo fora do contrato (anti-alucinação)
    with pytest.raises(ValidationError):
        MetricasOperacionais(metrica_inventada=123)


def test_ausente_vira_none():
    m = MetricasOperacionais(lancamentos_vgv_brl=1.0)
    assert m.vendas_liquidas_vgv_brl is None
