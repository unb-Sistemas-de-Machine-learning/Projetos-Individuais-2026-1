import pytest
from src.processing.schemas import ExtracaoConjuntura
from pydantic import ValidationError

def test_contrato_semantico_rejeita_negativos():
    with pytest.raises(ValidationError):
        ExtracaoConjuntura(lancamentos_vgv=-100.0)

def test_contrato_semantico_aceita_nulos():
    # Deve aceitar campos não encontrados no PDF
    extracao = ExtracaoConjuntura(lancamentos_vgv=None, unidades_vendidas=None)
    assert extracao.lancamentos_vgv is None

def test_contrato_semantico_valores_absolutos():
    extracao = ExtracaoConjuntura(lancamentos_vgv=1200000000.0)
    assert extracao.lancamentos_vgv == 1200000000.0
