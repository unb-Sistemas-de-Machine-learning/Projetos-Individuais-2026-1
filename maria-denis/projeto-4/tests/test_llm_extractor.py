"""Testes de llm_extractor.py usando cliente Anthropic mockado (sem rede real)."""

from unittest.mock import MagicMock

import pytest

from app.extraction.llm_extractor import extrair_metricas
from app.models.schema import ConfiancaExtracao, TipoDocumento


def _criar_resposta_mock(input_tool: dict) -> MagicMock:
    bloco = MagicMock()
    bloco.type = "tool_use"
    bloco.name = "registrar_metricas"
    bloco.input = input_tool

    resposta = MagicMock()
    resposta.content = [bloco]
    return resposta


def _cliente_mock(input_tool: dict) -> MagicMock:
    cliente = MagicMock()
    cliente.messages.create.return_value = _criar_resposta_mock(input_tool)
    return cliente


def test_extrair_metricas_retorna_extracao_valida():
    payload = {
        "documento_resumo": "Prévia operacional MRV 1T26",
        "metricas": [
            {
                "empresa": "MRV",
                "ano": 2026,
                "trimestre": 1,
                "tipo_documento": TipoDocumento.PREVIA_OPERACIONAL,
                "confianca_extracao": ConfiancaExtracao.ALTA,
                "lancamentos_rs_milhoes": 2500.0,
                "vendas_liquidas_rs_milhoes": 2100.0,
            }
        ],
    }
    resultado = extrair_metricas(["Texto do documento"], cliente=_cliente_mock(payload))

    assert resultado.metricas[0].empresa == "MRV"
    assert resultado.metricas[0].trimestre == 1
    assert resultado.metricas[0].lancamentos_rs_milhoes == 2500.0


def test_extrair_metricas_aceita_campos_opcionais_nulos():
    payload = {
        "documento_resumo": "Release resultados Direcional 4T25",
        "metricas": [
            {
                "empresa": "Direcional",
                "ano": 2025,
                "trimestre": 4,
                "tipo_documento": TipoDocumento.RELEASE_RESULTADOS,
                "confianca_extracao": ConfiancaExtracao.MEDIA,
            }
        ],
    }
    resultado = extrair_metricas(["chunk 1", "chunk 2"], cliente=_cliente_mock(payload))

    assert resultado.metricas[0].vso_percentual is None
    assert resultado.metricas[0].lucro_liquido_rs_milhoes is None


def test_extrair_metricas_levanta_erro_sem_tool_use():
    bloco_texto = MagicMock()
    bloco_texto.type = "text"

    resposta = MagicMock()
    resposta.content = [bloco_texto]

    cliente = MagicMock()
    cliente.messages.create.return_value = resposta

    with pytest.raises(RuntimeError, match="registrar_metricas"):
        extrair_metricas(["chunk"], cliente=cliente)
