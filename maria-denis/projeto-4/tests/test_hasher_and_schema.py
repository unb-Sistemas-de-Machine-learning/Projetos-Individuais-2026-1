"""Testes de idempotência (hasher.py) e validação básica do contrato (schema.py)."""

import pytest

from app.extraction.hasher import calcular_hash, documento_ja_processado
from app.models.schema import ConfiancaExtracao, MetricasTrimestrais, TipoDocumento


def test_calcular_hash_e_deterministico():
    conteudo = b"%PDF-1.4 conteudo fake de teste"
    assert calcular_hash(conteudo) == calcular_hash(conteudo)


def test_calcular_hash_muda_com_conteudo_diferente():
    assert calcular_hash(b"conteudo a") != calcular_hash(b"conteudo b")


def test_documento_ja_processado_detecta_hash_conhecido():
    hash_x = calcular_hash(b"documento x")
    assert documento_ja_processado(hash_x, {hash_x}) is True
    assert documento_ja_processado(hash_x, set()) is False


def _metrica_base(**overrides):
    base = dict(
        empresa="MRV",
        ano=2026,
        trimestre=1,
        tipo_documento=TipoDocumento.PREVIA_OPERACIONAL,
        confianca_extracao=ConfiancaExtracao.ALTA,
    )
    base.update(overrides)
    return base


def test_schema_rejeita_trimestre_invalido():
    with pytest.raises(ValueError):
        MetricasTrimestrais(**_metrica_base(trimestre=5))


def test_schema_aceita_vso_percentual_none():
    metrica = MetricasTrimestrais(**_metrica_base(vso_percentual=None))
    assert metrica.vso_percentual is None


def test_schema_rejeita_percentual_fora_do_intervalo():
    with pytest.raises(ValueError):
        MetricasTrimestrais(**_metrica_base(vso_percentual=150.0))
