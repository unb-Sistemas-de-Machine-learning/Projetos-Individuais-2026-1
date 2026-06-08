"""Resiliência a variações de layout + extração de valores absolutos.

Critério de avaliação central: o mesmo código deve extrair os mesmos valores
absolutos de dois layouts diferentes (tabela vs. slides) e IGNORAR as % de marketing.
"""
from src.uda.extractor import extract_from_pdf


def _to_dict(pdf_bytes):
    out = extract_from_pdf(pdf_bytes)
    assert len(out.registros) == 1
    r = out.registros[0]
    return r, r.metricas


def test_layout_tabela_extrai_absolutos(pdf_tabela):
    r, m = _to_dict(pdf_tabela)
    assert r.empresa == "Tenda"
    assert r.periodo == "1T2026"
    assert m.lancamentos_vgv_brl == 1_500_000_000
    assert m.lancamentos_unidades == 4_200
    assert m.vendas_liquidas_vgv_brl == 1_350_000_000
    assert m.vso_percent == 19.2
    assert m.landbank_vgv_brl == 12_500_000_000


def test_layout_slides_extrai_mesmos_absolutos(pdf_slides):
    r, m = _to_dict(pdf_slides)
    assert r.empresa == "Tenda"
    assert r.periodo == "1T2026"
    # Mesmos números do layout de tabela, apesar do formato totalmente diferente.
    assert m.lancamentos_vgv_brl == 1_500_000_000
    assert m.vendas_liquidas_vgv_brl == 1_350_000_000
    assert m.landbank_vgv_brl == 12_500_000_000


def test_dois_layouts_convergem(pdf_tabela, pdf_slides):
    _, mt = _to_dict(pdf_tabela)
    _, ms = _to_dict(pdf_slides)
    assert mt.lancamentos_vgv_brl == ms.lancamentos_vgv_brl
    assert mt.vendas_liquidas_vgv_brl == ms.vendas_liquidas_vgv_brl
    assert mt.distratos_vgv_brl == ms.distratos_vgv_brl


def test_percentuais_de_marketing_nao_viram_metrica(pdf_slides):
    # O "+18%" do slide não deve aparecer como valor de nenhuma métrica.
    _, m = _to_dict(pdf_slides)
    assert m.vso_percent == 19.2  # único percentual legítimo
    for vgv in (m.lancamentos_vgv_brl, m.vendas_liquidas_vgv_brl):
        assert vgv is None or vgv > 1_000_000  # nunca capturou "18" como VGV


def test_boletim_so_percentual_vira_null(boletim_real_bytes):
    # Boletim 3T25 só tem variações %% -> reconhece empresas mas marca métricas NULL.
    out = extract_from_pdf(boletim_real_bytes)
    empresas = {r.empresa for r in out.registros}
    assert {"MRV", "Cury", "Tenda"}.issubset(empresas)
    for r in out.registros:
        m = r.metricas
        assert m.lancamentos_vgv_brl is None
        assert m.vendas_liquidas_vgv_brl is None
