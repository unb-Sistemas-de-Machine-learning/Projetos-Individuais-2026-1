from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer
from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class DadosOperacionaisDB(Base):
    """Um registro por empresa e trimestre."""

    __tablename__ = "dados_operacionais"

    id = Column(Integer, primary_key=True, autoincrement=True)

    empresa = Column(String(50), nullable=False, index=True)
    ano = Column(Integer, nullable=False, index=True)
    trimestre = Column(Integer, nullable=False, index=True)

    lancamentos_unidades = Column(Integer, nullable=True)
    lancamentos_vgv_milhoes = Column(Float, nullable=True)
    vendas_unidades = Column(Integer, nullable=True)
    vendas_vgv_milhoes = Column(Float, nullable=True)
    vso_percentual = Column(Float, nullable=True)
    estoque_unidades = Column(Integer, nullable=True)

    confianca = Column(String(10), nullable=False, default="baixa")
    observacoes = Column(Text, nullable=True)

    fonte_pdf_url = Column(String(1000), nullable=False)
    fonte_pdf_hash = Column(String(64), nullable=False, index=True)
    data_extracao = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        UniqueConstraint("empresa", "ano", "trimestre", name="uq_empresa_periodo"),
        Index("idx_empresa_ano", "empresa", "ano"),
    )

    def __repr__(self) -> str:
        return f"<DadosOperacionais {self.empresa} {self.trimestre}T{self.ano}>"


class PdfCatalog(Base):
    """Catalogo de PDFs detectados e processados."""

    __tablename__ = "pdf_catalog"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pdf_hash = Column(String(64), nullable=False, unique=True, index=True)
    pdf_url = Column(String(1000), nullable=False)
    empresa = Column(String(50), nullable=True)

    processado = Column(Boolean, nullable=False, default=False)
    sucesso = Column(Boolean, nullable=True)
    erro_mensagem = Column(Text, nullable=True)

    data_deteccao = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    data_processamento = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        status = "ok" if self.sucesso else ("erro" if self.sucesso is False else "pendente")
        return f"<PdfCatalog {status} {self.empresa} {self.pdf_hash[:8]}...>"


class DataLineage(Base):
    """Linhagem entre uma linha operacional e o PDF que a originou."""

    __tablename__ = "data_lineage"

    id = Column(Integer, primary_key=True, autoincrement=True)

    dados_operacionais_id = Column(
        Integer,
        ForeignKey("dados_operacionais.id"),
        nullable=False,
        index=True,
    )
    pdf_catalog_id = Column(Integer, ForeignKey("pdf_catalog.id"), nullable=False)
    pdf_hash = Column(String(64), nullable=False, index=True)
    pdf_url = Column(String(1000), nullable=False)

    paginas_extraidas = Column(String(200), nullable=True)
    modelo_llm = Column(String(80), nullable=True)
    prompt_versao = Column(String(20), nullable=True)

    timestamp = Column(DateTime(timezone=True), nullable=False, default=utc_now)

