"""
catalog.py — Catálogo de Dados e Linhagem
==========================================
Responsabilidades:
1. Registrar cada PDF processado com seu hash SHA-256 (idempotência).
2. Armazenar os registros operacionais extraídos com linhagem completa.
3. Garantir que o mesmo PDF nunca seja enviado ao LLM duas vezes.

Banco de dados: SQLite via SQLModel (ORM leve, compatível com Pydantic).
"""

import hashlib
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger
from sqlmodel import Field, Session, SQLModel, create_engine, select

from .models import DadosOperacionais


# ---------------------------------------------------------------------------
# Modelos de banco de dados
# ---------------------------------------------------------------------------

class PDFCatalog(SQLModel, table=True):
    """Registro de cada PDF já processado (catálogo de linhagem)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    sha256: str = Field(index=True, unique=True, description="Hash SHA-256 do arquivo PDF")
    url: str = Field(description="URL de origem do PDF")
    empresa: str
    descoberto_em: datetime = Field(default_factory=datetime.utcnow)
    processado_em: Optional[datetime] = Field(default=None)
    status: str = Field(default="pendente")  # pendente | processado | erro
    erro_msg: Optional[str] = Field(default=None)


class RegistroOperacional(SQLModel, table=True):
    """Dados operacionais extraídos, com linhagem para o PDF de origem."""

    id: Optional[int] = Field(default=None, primary_key=True)

    # Linhagem
    source_pdf_hash: str = Field(index=True)
    source_pdf_url: str
    extracted_at: datetime

    # Identificadores
    empresa: str = Field(index=True)
    ano: int = Field(index=True)
    trimestre: int = Field(index=True)

    # Lançamentos
    lancamentos_unidades: Optional[int] = None
    lancamentos_vgv_mi: Optional[float] = None

    # Vendas
    vendas_unidades: Optional[int] = None
    vendas_vgv_mi: Optional[float] = None

    # Entregas
    entregas_unidades: Optional[int] = None

    # Estoque
    estoque_unidades: Optional[int] = None
    estoque_vgv_mi: Optional[float] = None


# ---------------------------------------------------------------------------
# Catálogo principal
# ---------------------------------------------------------------------------

class DataCatalog:
    """Interface para todas as operações no banco de dados do pipeline."""

    def __init__(self, db_path: str = "data/pipeline.db"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        engine_url = f"sqlite:///{db_path}"
        self.engine = create_engine(engine_url, echo=False)
        SQLModel.metadata.create_all(self.engine)
        logger.info(f"Catálogo inicializado em: {db_path}")

    # ------------------------------------------------------------------
    # Hashing
    # ------------------------------------------------------------------

    @staticmethod
    def hash_bytes(content: bytes) -> str:
        """Calcula SHA-256 de um conteúdo em bytes."""
        return hashlib.sha256(content).hexdigest()

    @staticmethod
    def hash_url(url: str) -> str:
        """Calcula SHA-256 de uma URL (fallback quando não temos o conteúdo)."""
        return hashlib.sha256(url.encode()).hexdigest()

    # ------------------------------------------------------------------
    # Idempotência
    # ------------------------------------------------------------------

    def ja_processado(self, sha256: str) -> bool:
        """Retorna True se o PDF já foi processado com sucesso."""
        with Session(self.engine) as session:
            entry = session.exec(
                select(PDFCatalog).where(
                    PDFCatalog.sha256 == sha256,
                    PDFCatalog.status == "processado",
                )
            ).first()
            return entry is not None

    def registrar_pdf(self, sha256: str, url: str, empresa: str) -> PDFCatalog:
        """Registra um novo PDF no catálogo (status: pendente)."""
        with Session(self.engine) as session:
            # Verifica se já existe (qualquer status)
            existente = session.exec(
                select(PDFCatalog).where(PDFCatalog.sha256 == sha256)
            ).first()
            if existente:
                return existente

            entry = PDFCatalog(sha256=sha256, url=url, empresa=empresa)
            session.add(entry)
            session.commit()
            session.refresh(entry)
            logger.info(f"PDF registrado no catálogo: {url[:80]}... [{sha256[:8]}]")
            return entry

    def marcar_processado(self, sha256: str) -> None:
        with Session(self.engine) as session:
            entry = session.exec(
                select(PDFCatalog).where(PDFCatalog.sha256 == sha256)
            ).first()
            if entry:
                entry.status = "processado"
                entry.processado_em = datetime.utcnow()
                session.add(entry)
                session.commit()

    def marcar_erro(self, sha256: str, msg: str) -> None:
        with Session(self.engine) as session:
            entry = session.exec(
                select(PDFCatalog).where(PDFCatalog.sha256 == sha256)
            ).first()
            if entry:
                entry.status = "erro"
                entry.erro_msg = msg[:500]
                session.add(entry)
                session.commit()

    # ------------------------------------------------------------------
    # Persistência de registros operacionais
    # ------------------------------------------------------------------

    def salvar_registros(self, registros: list[DadosOperacionais]) -> int:
        """Persiste registros extraídos. Retorna quantos foram salvos."""
        salvos = 0
        with Session(self.engine) as session:
            for dado in registros:
                # Evita duplicata por (empresa, ano, trimestre, hash)
                existente = session.exec(
                    select(RegistroOperacional).where(
                        RegistroOperacional.empresa == dado.empresa,
                        RegistroOperacional.ano == dado.ano,
                        RegistroOperacional.trimestre == dado.trimestre,
                        RegistroOperacional.source_pdf_hash == dado.source_pdf_hash,
                    )
                ).first()
                if existente:
                    logger.debug(
                        f"Registro já existe: {dado.empresa} {dado.ano}T{dado.trimestre}"
                    )
                    continue

                reg = RegistroOperacional(
                    source_pdf_hash=dado.source_pdf_hash,
                    source_pdf_url=dado.source_pdf_url,
                    extracted_at=dado.extracted_at,
                    empresa=dado.empresa,
                    ano=dado.ano,
                    trimestre=dado.trimestre,
                    lancamentos_unidades=dado.lancamentos_unidades,
                    lancamentos_vgv_mi=dado.lancamentos_vgv_mi,
                    vendas_unidades=dado.vendas_unidades,
                    vendas_vgv_mi=dado.vendas_vgv_mi,
                    entregas_unidades=dado.entregas_unidades,
                    estoque_unidades=dado.estoque_unidades,
                    estoque_vgv_mi=dado.estoque_vgv_mi,
                )
                session.add(reg)
                salvos += 1

            session.commit()
        logger.info(f"{salvos} registro(s) novo(s) salvo(s)")
        return salvos

    # ------------------------------------------------------------------
    # Consultas (usadas pela API)
    # ------------------------------------------------------------------

    def consultar(
        self,
        empresa: Optional[str] = None,
        ano: Optional[int] = None,
        trimestre: Optional[int] = None,
    ) -> list[RegistroOperacional]:
        with Session(self.engine) as session:
            query = select(RegistroOperacional)
            if empresa:
                query = query.where(
                    RegistroOperacional.empresa.ilike(f"%{empresa}%")
                )
            if ano:
                query = query.where(RegistroOperacional.ano == ano)
            if trimestre:
                query = query.where(RegistroOperacional.trimestre == trimestre)
            return session.exec(query.order_by(
                RegistroOperacional.empresa,
                RegistroOperacional.ano,
                RegistroOperacional.trimestre,
            )).all()

    def listar_catalogo(self) -> list[PDFCatalog]:
        with Session(self.engine) as session:
            return session.exec(select(PDFCatalog)).all()
