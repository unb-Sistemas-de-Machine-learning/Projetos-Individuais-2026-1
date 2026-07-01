"""Testes de orquestração do pipeline com mocks de LLM e scraper."""

from unittest.mock import MagicMock, patch

import pymupdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.orm import Base, Documento, Metrica
from app.models.schema import ConfiancaExtracao, ExtracaoLLMResponse, MetricasTrimestrais, TipoDocumento
from app.pipeline import processar_documento


@pytest.fixture
def db_memoria():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    yield db
    db.close()
    engine.dispose()


def _pdf_simples_bytes() -> bytes:
    """Gera um PDF de 2 páginas em memória via PyMuPDF."""
    doc = pymupdf.open()
    for texto in ["Prévia operacional 1T26 — MRV", "Vendas: R$ 2.500 mi — Lançamentos: R$ 2.800 mi"]:
        pag = doc.new_page()
        pag.insert_text((50, 72), texto)
    return doc.tobytes()


def _extracao_mock() -> ExtracaoLLMResponse:
    return ExtracaoLLMResponse(
        documento_resumo="Prévia MRV 1T26",
        metricas=[
            MetricasTrimestrais(
                empresa="MRV",
                ano=2026,
                trimestre=1,
                tipo_documento=TipoDocumento.PREVIA_OPERACIONAL,
                confianca_extracao=ConfiancaExtracao.ALTA,
                vendas_liquidas_rs_milhoes=2500.0,
                lancamentos_rs_milhoes=2800.0,
            )
        ],
    )


def test_processar_documento_cria_documento_e_metrica(db_memoria):
    with patch("app.pipeline.extrair_metricas", return_value=_extracao_mock()):
        doc = processar_documento(
            url="https://ri.mrv.com.br/previa-1t26.pdf",
            nome="Prévia operacional 1T26",
            empresa="MRV",
            conteudo_pdf=_pdf_simples_bytes(),
            db=db_memoria,
        )

    assert doc is not None
    assert db_memoria.query(Documento).count() == 1
    assert db_memoria.query(Metrica).count() == 1
    metrica = db_memoria.query(Metrica).first()
    assert metrica.empresa == "MRV"
    assert metrica.trimestre == 1


def test_processar_documento_idempotente(db_memoria):
    pdf = _pdf_simples_bytes()
    with patch("app.pipeline.extrair_metricas", return_value=_extracao_mock()):
        processar_documento(
            url="https://ri.mrv.com.br/previa-1t26.pdf",
            nome="Prévia operacional 1T26",
            empresa="MRV",
            conteudo_pdf=pdf,
            db=db_memoria,
        )
        resultado = processar_documento(
            url="https://ri.mrv.com.br/previa-1t26.pdf",
            nome="Prévia operacional 1T26 (cópia)",
            empresa="MRV",
            conteudo_pdf=pdf,
            db=db_memoria,
        )

    assert resultado is None
    assert db_memoria.query(Documento).count() == 1
