"""Testes da API REST com TestClient do FastAPI e banco SQLite em memória."""

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.main import app
from app.database import get_db
from app.models.orm import Base, Documento, Metrica
from app.models.schema import ConfiancaExtracao, TipoDocumento


@pytest.fixture
def db_teste():
    # StaticPool força o mesmo objeto de conexão em todas as threads/chamadas,
    # garantindo que o banco :memory: não seja recriado vazio a cada acesso.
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


@pytest.fixture
def client(db_teste):
    app.dependency_overrides[get_db] = lambda: db_teste
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def documento_e_metrica(db_teste):
    doc = Documento(
        empresa="MRV",
        url_origem="https://ri.mrv.com.br/previa-1t26.pdf",
        hash_sha256="a" * 64,
        tipo_documento=TipoDocumento.PREVIA_OPERACIONAL,
        data_processamento=dt.datetime(2026, 6, 30, tzinfo=dt.timezone.utc),
    )
    db_teste.add(doc)
    db_teste.flush()

    metrica = Metrica(
        documento_id=doc.id,
        empresa="MRV",
        ticker="MRVE3",
        ano=2026,
        trimestre=1,
        lancamentos_rs_milhoes=2800.0,
        vendas_liquidas_rs_milhoes=2500.0,
        confianca_extracao=ConfiancaExtracao.ALTA,
    )
    db_teste.add(metrica)
    db_teste.commit()
    return doc, metrica


def test_conjuntura_retorna_lista_vazia_sem_dados(client):
    resp = client.get("/api/conjuntura")
    assert resp.status_code == 200
    assert resp.json() == []


def test_conjuntura_retorna_metrica_cadastrada(client, documento_e_metrica):
    resp = client.get("/api/conjuntura")
    assert resp.status_code == 200
    dados = resp.json()
    assert len(dados) == 1
    assert dados[0]["empresa"] == "MRV"
    assert dados[0]["trimestre"] == 1


def test_conjuntura_filtra_por_empresa(client, documento_e_metrica):
    resp = client.get("/api/conjuntura?empresa=MRV")
    assert resp.status_code == 200
    assert len(resp.json()) == 1

    resp2 = client.get("/api/conjuntura?empresa=Direcional")
    assert resp2.status_code == 200
    assert resp2.json() == []


def test_conjuntura_filtra_por_ano_e_trimestre(client, documento_e_metrica):
    resp = client.get("/api/conjuntura?ano=2026&trimestre=1")
    assert resp.status_code == 200
    assert len(resp.json()) == 1

    resp2 = client.get("/api/conjuntura?ano=2025")
    assert resp2.status_code == 200
    assert resp2.json() == []


def test_linhagem_retorna_documento_com_metricas(client, documento_e_metrica):
    doc, _ = documento_e_metrica
    resp = client.get(f"/api/documentos/{doc.id}/linhagem")
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["hash_sha256"] == "a" * 64
    assert dados["url_origem"] == "https://ri.mrv.com.br/previa-1t26.pdf"
    assert len(dados["metricas"]) == 1


def test_linhagem_retorna_404_para_id_inexistente(client):
    resp = client.get("/api/documentos/9999/linhagem")
    assert resp.status_code == 404
