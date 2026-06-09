from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum
from datetime import datetime
from src.core.database import Base

class DocumentStatus(enum.Enum):
    PENDING = "PENDING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"

class Documento(Base):
    __tablename__ = "documentos"

    id = Column(Integer, primary_key=True, index=True)
    hash_arquivo = Column(String, unique=True, index=True, nullable=False)
    empresa = Column(String, index=True, nullable=False)
    url_origem = Column(String, nullable=False)
    trimestre = Column(Integer, nullable=False)
    ano = Column(Integer, nullable=False)
    data_coleta = Column(DateTime, default=datetime.utcnow)
    status = Column(Enum(DocumentStatus), default=DocumentStatus.PENDING)
    
    conjuntura = relationship("Conjuntura", back_populates="documento", uselist=False)

class Conjuntura(Base):
    __tablename__ = "conjuntura"

    id = Column(Integer, primary_key=True, index=True)
    documento_id = Column(Integer, ForeignKey("documentos.id"), unique=True)
    
    lancamentos_vgv = Column(Float, nullable=True)
    vendas_liquidas = Column(Float, nullable=True)
    distratos = Column(Float, nullable=True)
    vendas_contratadas = Column(Float, nullable=True)
    banco_terrenos = Column(Float, nullable=True)
    unidades_lancadas = Column(Integer, nullable=True)
    unidades_vendidas = Column(Integer, nullable=True)

    documento = relationship("Documento", back_populates="conjuntura")
