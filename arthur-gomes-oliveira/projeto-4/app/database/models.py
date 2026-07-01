from sqlalchemy import Column, Integer, String, Float, DateTime, Text
from sqlalchemy.orm import DeclarativeBase
from datetime import datetime, timezone


class Base(DeclarativeBase):
    pass


class DadoOperacional(Base):
    __tablename__ = "dados_operacionais"

    id = Column(Integer, primary_key=True, autoincrement=True)
    empresa = Column(String, nullable=False, index=True)
    ano = Column(Integer, nullable=False, index=True)
    trimestre = Column(String(2), nullable=False, index=True)

    vendas_contratadas = Column(Float, nullable=True)
    unidades_vendidas = Column(Integer, nullable=True)
    vso = Column(Float, nullable=True)

    lancamentos_valor = Column(Float, nullable=True)
    unidades_lancadas = Column(Integer, nullable=True)

    estoque_valor = Column(Float, nullable=True)
    unidades_estoque = Column(Integer, nullable=True)

    # linhagem
    fonte_url = Column(String, nullable=False)
    hash_documento = Column(String(64), nullable=False, index=True)
    data_coleta = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))


class DocumentoCatalogo(Base):
    __tablename__ = "documentos_catalogo"

    id = Column(Integer, primary_key=True, autoincrement=True)
    hash_documento = Column(String(64), nullable=False, unique=True, index=True)
    url = Column(String, nullable=False)
    empresa = Column(String, nullable=False)
    data_processamento = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    # "processado" | "duplicado" | "erro_validacao" | "erro_llm"
    status = Column(String, nullable=False, default="processado")
    erro_detalhe = Column(Text, nullable=True)
