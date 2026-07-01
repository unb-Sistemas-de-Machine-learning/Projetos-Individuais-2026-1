"""
Testa os endpoints da API com banco SQLite em memória.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.models import Base
from app.database.session import get_db

engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,  # garante que todas as conexões compartilhem o mesmo banco em memória
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_conjuntura_vazia():
    r = client.get("/api/conjuntura")
    assert r.status_code == 200
    assert r.json()["total"] == 0
    assert r.json()["dados"] == []


def test_catalogo_vazio():
    r = client.get("/api/catalogo")
    assert r.status_code == 200
    assert r.json()["total"] == 0


def test_conjuntura_id_inexistente():
    r = client.get("/api/conjuntura/9999")
    assert r.status_code == 404


def test_processar_url_invalida():
    r = client.post("/api/processar", json={"url": "https://naoexiste.invalido/arquivo.pdf", "empresa": "Teste"})
    assert r.status_code == 400
