"""Testes unitários do pipeline UDA."""

import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Garante que src/ está no path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from catalog import Catalogo
from extractor import (
    _eh_pagina_relevante,
    calcular_hash_bytes,
    calcular_hash_arquivo,
    extrair_dados_com_llm,
)
from models import ResultadoExtracao, Trimestre
from crawler import inferir_periodo


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def catalogo_temp(tmp_path):
    return Catalogo(str(tmp_path / "test.db"))


@pytest.fixture
def resultado_mrv():
    return ResultadoExtracao(
        empresa="MRV",
        ano=2025,
        trimestre=Trimestre.T3,
        lancamentos_vgv_milhoes=2500.0,
        lancamentos_unidades=5200,
        vendas_vgv_milhoes=2300.0,
        vendas_unidades=4900,
        vso_percentual=32.5,
        estoque_vgv_milhoes=8000.0,
        estoque_unidades=15000,
        landbank_vgv_milhoes=45000.0,
        entregas_unidades=6100,
        receita_liquida_milhoes=1800.0,
        margem_bruta_percentual=35.2,
        divida_liquida_milhoes=1200.0,
        fonte_url="https://ri.mrv.com.br/previa-3t25.pdf",
        fonte_hash_sha256="abc123def456",
        data_processamento=datetime.now(timezone.utc),
        nome_arquivo="previa-3t25.pdf",
    )


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------


class TestModelos:
    def test_trimestre_enum_aceita_string(self):
        r = ResultadoExtracao(empresa="Cury", ano=2025, trimestre="3T")
        assert r.trimestre == Trimestre.T3

    def test_campos_opcionais_sao_none_por_padrao(self):
        r = ResultadoExtracao(empresa="Tenda", ano=2024, trimestre="1T")
        assert r.lancamentos_vgv_milhoes is None
        assert r.vendas_unidades is None
        assert r.fonte_url is None

    def test_ano_invalido_levanta_erro(self):
        with pytest.raises(Exception):
            ResultadoExtracao(empresa="MRV", ano=1999, trimestre="1T")

    def test_todos_os_trimestres_validos(self):
        for t in ("1T", "2T", "3T", "4T"):
            r = ResultadoExtracao(empresa="X", ano=2025, trimestre=t)
            assert r.trimestre == t


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------


class TestCatalogo:
    def test_documento_novo_nao_esta_processado(self, catalogo_temp):
        assert not catalogo_temp.ja_processado("hash_inexistente_xyz")

    def test_salvar_e_verificar_idempotencia(self, catalogo_temp, resultado_mrv):
        catalogo_temp.registrar_documento(
            resultado_mrv.fonte_hash_sha256,
            resultado_mrv.fonte_url,
            resultado_mrv.nome_arquivo,
            resultado_mrv.empresa,
            resultado_mrv.ano,
            resultado_mrv.trimestre,
        )
        catalogo_temp.salvar_metricas(resultado_mrv)
        assert catalogo_temp.ja_processado(resultado_mrv.fonte_hash_sha256)

    def test_consulta_por_empresa(self, catalogo_temp, resultado_mrv):
        catalogo_temp.registrar_documento(
            resultado_mrv.fonte_hash_sha256,
            resultado_mrv.fonte_url,
            resultado_mrv.nome_arquivo,
            resultado_mrv.empresa,
            resultado_mrv.ano,
            resultado_mrv.trimestre,
        )
        catalogo_temp.salvar_metricas(resultado_mrv)

        dados = catalogo_temp.consultar_metricas(empresa="MRV")
        assert len(dados) == 1
        assert dados[0]["lancamentos_vgv_milhoes"] == 2500.0

    def test_consulta_por_periodo(self, catalogo_temp, resultado_mrv):
        catalogo_temp.registrar_documento(
            resultado_mrv.fonte_hash_sha256,
            resultado_mrv.fonte_url,
            resultado_mrv.nome_arquivo,
            resultado_mrv.empresa,
            resultado_mrv.ano,
            resultado_mrv.trimestre,
        )
        catalogo_temp.salvar_metricas(resultado_mrv)

        assert len(catalogo_temp.consultar_metricas(ano=2025, trimestre="3T")) == 1
        assert len(catalogo_temp.consultar_metricas(ano=2024, trimestre="1T")) == 0

    def test_upsert_nao_duplica_empresa_periodo(self, catalogo_temp, resultado_mrv):
        """Reprocessar o mesmo (empresa, ano, trimestre) deve atualizar, não duplicar."""
        catalogo_temp.registrar_documento(
            resultado_mrv.fonte_hash_sha256,
            resultado_mrv.fonte_url,
            resultado_mrv.nome_arquivo,
            resultado_mrv.empresa,
            resultado_mrv.ano,
            resultado_mrv.trimestre,
        )
        catalogo_temp.salvar_metricas(resultado_mrv)

        v2 = resultado_mrv.model_copy(
            update={"lancamentos_vgv_milhoes": 9999.0, "fonte_hash_sha256": "novo_hash"}
        )
        catalogo_temp.registrar_documento(
            "novo_hash", resultado_mrv.fonte_url, resultado_mrv.nome_arquivo,
            resultado_mrv.empresa, resultado_mrv.ano, resultado_mrv.trimestre,
        )
        catalogo_temp.salvar_metricas(v2)

        dados = catalogo_temp.consultar_metricas(empresa="MRV", ano=2025, trimestre="3T")
        assert len(dados) == 1
        assert dados[0]["lancamentos_vgv_milhoes"] == 9999.0

    def test_listar_empresas(self, catalogo_temp, resultado_mrv):
        catalogo_temp.registrar_documento(
            resultado_mrv.fonte_hash_sha256,
            resultado_mrv.fonte_url,
            resultado_mrv.nome_arquivo,
            resultado_mrv.empresa,
            resultado_mrv.ano,
            resultado_mrv.trimestre,
        )
        catalogo_temp.salvar_metricas(resultado_mrv)
        assert "MRV" in catalogo_temp.listar_empresas()

    def test_marcar_erro(self, catalogo_temp, resultado_mrv):
        catalogo_temp.registrar_documento(
            resultado_mrv.fonte_hash_sha256,
            resultado_mrv.fonte_url,
            resultado_mrv.nome_arquivo,
            resultado_mrv.empresa,
            resultado_mrv.ano,
            resultado_mrv.trimestre,
        )
        catalogo_temp.marcar_erro(resultado_mrv.fonte_hash_sha256, "Falha de parsing")
        docs = catalogo_temp.listar_documentos()
        assert docs[0]["status"] == "erro"
        assert "Falha" in docs[0]["erro_mensagem"]


# ---------------------------------------------------------------------------
# Extractor
# ---------------------------------------------------------------------------


class TestExtractor:
    def test_hash_bytes_deterministico(self):
        dados = b"conteudo_pdf_simulado"
        assert calcular_hash_bytes(dados) == calcular_hash_bytes(dados)
        assert len(calcular_hash_bytes(dados)) == 64

    def test_hash_arquivo(self, tmp_path):
        f = tmp_path / "teste.pdf"
        f.write_bytes(b"conteudo")
        assert len(calcular_hash_arquivo(f)) == 64

    def test_hash_arquivos_distintos_diferem(self, tmp_path):
        a = tmp_path / "a.pdf"
        b = tmp_path / "b.pdf"
        a.write_bytes(b"conteudo_a")
        b.write_bytes(b"conteudo_b")
        assert calcular_hash_arquivo(a) != calcular_hash_arquivo(b)

    def test_pagina_relevante_com_metricas(self):
        assert _eh_pagina_relevante("Total de lançamentos no trimestre: 1.200 unidades")
        assert _eh_pagina_relevante("VGV de vendas contratadas: R$ 500 milhões")
        assert _eh_pagina_relevante("Estoque disponível: 3.500 unidades")
        assert _eh_pagina_relevante("VSO do período foi de 28%")

    def test_pagina_irrelevante(self):
        assert not _eh_pagina_relevante("Carta aos acionistas: este foi um ano de transformação")
        assert not _eh_pagina_relevante("Governança corporativa e estrutura de gestão")
        assert not _eh_pagina_relevante("Mensagem do CEO sobre sustentabilidade")

    def test_extracao_com_llm_mockado(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = MagicMock(
            content=[
                MagicMock(
                    text="""{
                        "empresa": "MRV",
                        "ano": 2025,
                        "trimestre": "3T",
                        "lancamentos_vgv_milhoes": 2500.0,
                        "lancamentos_unidades": 5200,
                        "vendas_vgv_milhoes": 2300.0,
                        "vendas_unidades": null,
                        "vso_percentual": 32.5,
                        "estoque_vgv_milhoes": null,
                        "estoque_unidades": null,
                        "landbank_vgv_milhoes": null,
                        "entregas_unidades": null,
                        "receita_liquida_milhoes": null,
                        "margem_bruta_percentual": null,
                        "divida_liquida_milhoes": null
                    }"""
                )
            ]
        )

        resultado = extrair_dados_com_llm(
            "Texto de exemplo do relatório...", "MRV", 2025, "3T", mock_client
        )

        assert resultado.empresa == "MRV"
        assert resultado.lancamentos_vgv_milhoes == 2500.0
        assert resultado.vendas_unidades is None
        assert resultado.trimestre == Trimestre.T3

    def test_extracao_ignora_markdown_no_json(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = MagicMock(
            content=[
                MagicMock(
                    text="""```json
{
    "empresa": "Cury",
    "ano": 2024,
    "trimestre": "2T",
    "lancamentos_vgv_milhoes": 800.0,
    "lancamentos_unidades": null,
    "vendas_vgv_milhoes": null,
    "vendas_unidades": null,
    "vso_percentual": null,
    "estoque_vgv_milhoes": null,
    "estoque_unidades": null,
    "landbank_vgv_milhoes": null,
    "entregas_unidades": null,
    "receita_liquida_milhoes": null,
    "margem_bruta_percentual": null,
    "divida_liquida_milhoes": null
}
```"""
                )
            ]
        )
        resultado = extrair_dados_com_llm("texto...", "Cury", 2024, "2T", mock_client)
        assert resultado.empresa == "Cury"
        assert resultado.lancamentos_vgv_milhoes == 800.0


# ---------------------------------------------------------------------------
# Crawler utilitários
# ---------------------------------------------------------------------------


class TestInferirPeriodo:
    def test_padrao_3T25(self):
        tri, ano = inferir_periodo("previa_3T25.pdf")
        assert tri == "3T"
        assert ano == 2025

    def test_padrao_1t2024(self):
        tri, ano = inferir_periodo("resultado_1t2024.pdf")
        assert tri == "1T"
        assert ano == 2024

    def test_padrao_ano_primeiro(self):
        tri, ano = inferir_periodo("2025_4T_direcional.pdf")
        assert tri == "4T"
        assert ano == 2025

    def test_fallback_retorna_trimestre_atual(self):
        from datetime import datetime
        tri, ano = inferir_periodo("documento_sem_periodo.pdf")
        tri_esperado = (datetime.now().month - 1) // 3 + 1
        assert ano == datetime.now().year
        assert tri == f"{tri_esperado}T"
