"""Testes do catálogo de dados e linhagem (app/models/orm.py)."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.orm import Base, Documento, Metrica
from app.models.schema import ConfiancaExtracao, TipoDocumento


def _engine_em_memoria():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_metrica_preserva_linhagem_ate_documento_origem():
    engine = _engine_em_memoria()

    with Session(engine) as session:
        documento = Documento(
            empresa="MRV",
            url_origem="https://ri.mrv.com.br/previa-1t26.pdf",
            hash_sha256="a" * 64,
            tipo_documento=TipoDocumento.PREVIA_OPERACIONAL,
        )
        documento.metricas.append(
            Metrica(
                empresa="MRV",
                ano=2026,
                trimestre=1,
                vendas_liquidas_rs_milhoes=950.5,
                confianca_extracao=ConfiancaExtracao.ALTA,
            )
        )
        session.add(documento)
        session.commit()

        metrica = session.query(Metrica).one()
        assert metrica.documento.hash_sha256 == "a" * 64
        assert metrica.documento.url_origem.endswith(".pdf")
        assert metrica.documento.empresa == "MRV"


def test_hash_sha256_e_unico_por_documento():
    engine = _engine_em_memoria()

    with Session(engine) as session:
        session.add(
            Documento(
                empresa="Cury",
                url_origem="https://ri.cury.net/release-3t25.pdf",
                hash_sha256="b" * 64,
                tipo_documento=TipoDocumento.RELEASE_RESULTADOS,
            )
        )
        session.commit()

        session.add(
            Documento(
                empresa="Cury",
                url_origem="https://outra-url.com/mesmo-arquivo.pdf",
                hash_sha256="b" * 64,
                tipo_documento=TipoDocumento.RELEASE_RESULTADOS,
            )
        )

        with pytest.raises(IntegrityError):
            session.commit()
