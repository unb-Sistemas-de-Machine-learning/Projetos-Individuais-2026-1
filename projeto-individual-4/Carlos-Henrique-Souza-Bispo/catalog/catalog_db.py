from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, func
from sqlalchemy.orm import Session, sessionmaker

from processing.validator import normalize_company_name

from .models import Base, DadosOperacionaisDB, DataLineage, PdfCatalog, utc_now

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("UDA_DB_PATH", str(PROJECT_ROOT / "data" / "catalog.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
    echo=os.getenv("UDA_SQL_ECHO", "0") == "1",
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    """Cria as tabelas do catalogo quando ainda nao existem."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    logger.info("Banco inicializado em %s", DB_PATH)


@contextmanager
def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def is_hash_known(pdf_hash: str) -> bool:
    """Retorna True quando um PDF ja foi processado com sucesso."""
    with get_session() as session:
        return (
            session.query(PdfCatalog)
            .filter(PdfCatalog.pdf_hash == pdf_hash, PdfCatalog.sucesso.is_(True))
            .first()
            is not None
        )


def get_pdf_by_hash(pdf_hash: str) -> PdfCatalog | None:
    with get_session() as session:
        return session.query(PdfCatalog).filter(PdfCatalog.pdf_hash == pdf_hash).first()


def register_pdf_detected(pdf_hash: str, pdf_url: str, empresa: str | None = None) -> int:
    """Registra um PDF no catalogo e retorna seu id."""
    with get_session() as session:
        existing = session.query(PdfCatalog).filter(PdfCatalog.pdf_hash == pdf_hash).first()
        if existing:
            if empresa and not existing.empresa:
                existing.empresa = normalize_company_name(empresa)
            if pdf_url and existing.pdf_url != pdf_url:
                existing.pdf_url = pdf_url
            session.flush()
            return int(existing.id)

        entry = PdfCatalog(
            pdf_hash=pdf_hash,
            pdf_url=pdf_url,
            empresa=normalize_company_name(empresa) if empresa else None,
            processado=False,
            data_deteccao=utc_now(),
        )
        session.add(entry)
        session.flush()
        return int(entry.id)


def mark_pdf_processing_success(pdf_hash: str) -> None:
    with get_session() as session:
        entry = session.query(PdfCatalog).filter(PdfCatalog.pdf_hash == pdf_hash).first()
        if entry:
            entry.processado = True
            entry.sucesso = True
            entry.erro_mensagem = None
            entry.data_processamento = utc_now()


def mark_pdf_processing_failed(pdf_hash: str, error_message: str) -> None:
    with get_session() as session:
        entry = session.query(PdfCatalog).filter(PdfCatalog.pdf_hash == pdf_hash).first()
        if entry:
            entry.processado = True
            entry.sucesso = False
            entry.erro_mensagem = error_message[:1000]
            entry.data_processamento = utc_now()


def _coerce_datetime(value: object) -> object:
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return value
    return value


def save_or_update_dados(
    dados_dict: dict,
    pdf_catalog_id: int,
    paginas_extraidas: list[int] | None = None,
    modelo_llm: str = "gemini-2.5-flash",
    prompt_versao: str = "v1.0",
) -> int:
    """Salva ou atualiza dados por chave unica empresa/ano/trimestre."""
    data = dados_dict.copy()
    data["empresa"] = normalize_company_name(str(data["empresa"]))
    if "data_extracao" in data:
        data["data_extracao"] = _coerce_datetime(data["data_extracao"])

    with get_session() as session:
        existing = (
            session.query(DadosOperacionaisDB)
            .filter(
                DadosOperacionaisDB.empresa == data["empresa"],
                DadosOperacionaisDB.ano == data["ano"],
                DadosOperacionaisDB.trimestre == data["trimestre"],
            )
            .first()
        )

        columns = DadosOperacionaisDB.__table__.columns.keys()
        payload = {key: value for key, value in data.items() if key in columns and key != "id"}

        if existing:
            for key, value in payload.items():
                setattr(existing, key, value)
            dados_id = int(existing.id)
            logger.info("Registro atualizado: %s %sT%s", data["empresa"], data["trimestre"], data["ano"])
        else:
            record = DadosOperacionaisDB(**payload)
            session.add(record)
            session.flush()
            dados_id = int(record.id)
            logger.info("Registro salvo: %s %sT%s", data["empresa"], data["trimestre"], data["ano"])

        unique_pages = sorted(set(paginas_extraidas or []))
        lineage = DataLineage(
            dados_operacionais_id=dados_id,
            pdf_catalog_id=pdf_catalog_id,
            pdf_hash=data["fonte_pdf_hash"],
            pdf_url=data["fonte_pdf_url"],
            paginas_extraidas=",".join(str(page) for page in unique_pages) or None,
            modelo_llm=modelo_llm,
            prompt_versao=prompt_versao,
        )
        session.add(lineage)
        return dados_id


def query_conjuntura(
    empresa: str | None = None,
    ano: int | None = None,
    trimestre: int | None = None,
) -> list[DadosOperacionaisDB]:
    with get_session() as session:
        query = session.query(DadosOperacionaisDB)

        if empresa:
            query = query.filter(DadosOperacionaisDB.empresa == normalize_company_name(empresa))
        if ano:
            query = query.filter(DadosOperacionaisDB.ano == ano)
        if trimestre:
            query = query.filter(DadosOperacionaisDB.trimestre == trimestre)

        return (
            query.order_by(
                DadosOperacionaisDB.ano.desc(),
                DadosOperacionaisDB.trimestre.desc(),
                DadosOperacionaisDB.empresa.asc(),
            )
            .all()
        )


def list_empresas() -> list[str]:
    with get_session() as session:
        rows = session.query(DadosOperacionaisDB.empresa).distinct().order_by(DadosOperacionaisDB.empresa).all()
        return [row[0] for row in rows]


def list_periodos() -> list[dict[str, int | str]]:
    with get_session() as session:
        rows = (
            session.query(DadosOperacionaisDB.ano, DadosOperacionaisDB.trimestre)
            .group_by(DadosOperacionaisDB.ano, DadosOperacionaisDB.trimestre)
            .order_by(DadosOperacionaisDB.ano.desc(), DadosOperacionaisDB.trimestre.desc())
            .all()
        )
        return [{"ano": ano, "trimestre": tri, "label": f"{tri}T{ano}"} for ano, tri in rows]


def catalog_summary() -> dict[str, int]:
    with get_session() as session:
        return {
            "pdfs_detectados": session.query(PdfCatalog).count(),
            "pdfs_sucesso": session.query(PdfCatalog).filter(PdfCatalog.sucesso.is_(True)).count(),
            "pdfs_erro": session.query(PdfCatalog).filter(PdfCatalog.sucesso.is_(False)).count(),
            "registros_dados": session.query(DadosOperacionaisDB).count(),
            "empresas": session.query(func.count(func.distinct(DadosOperacionaisDB.empresa))).scalar() or 0,
        }
