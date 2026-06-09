# SKILL 05 â€” CatÃ¡logo de Dados e Linhagem
> **Como configurar o banco SQLite, registrar linhagem e garantir idempotÃªncia**

---

## Objetivo

O CatÃ¡logo de Dados Ã© responsÃ¡vel por:
1. **Armazenar** os dados extraÃ­dos (tabela principal)
2. **Registrar linhagem** de cada dado (de qual PDF veio, quando foi extraÃ­do)
3. **Garantir idempotÃªncia** (hash SHA-256 evita processar o mesmo PDF duas vezes)
4. **Rastrear erros** (PDFs que falharam na extraÃ§Ã£o)

---

## Modelos do Banco (`catalog/models.py`)

```python
# catalog/models.py

from datetime import datetime
from sqlalchemy import (
    Column, Integer, Float, String, DateTime, 
    Boolean, Text, UniqueConstraint, Index
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class DadosOperacionaisDB(Base):
    """
    Tabela principal: um registro por empresa/trimestre.
    Chave Ãºnica: (empresa, ano, trimestre) â€” evita duplicatas.
    """
    __tablename__ = "dados_operacionais"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # IdentificaÃ§Ã£o
    empresa = Column(String(50), nullable=False, index=True)
    ano = Column(Integer, nullable=False, index=True)
    trimestre = Column(Integer, nullable=False, index=True)
    
    # Dados de LanÃ§amentos
    lancamentos_unidades = Column(Integer, nullable=True)
    lancamentos_vgv_milhoes = Column(Float, nullable=True)
    
    # Dados de Vendas
    vendas_unidades = Column(Integer, nullable=True)
    vendas_vgv_milhoes = Column(Float, nullable=True)
    
    # Outras mÃ©tricas
    vso_percentual = Column(Float, nullable=True)
    estoque_unidades = Column(Integer, nullable=True)
    
    # Qualidade da extraÃ§Ã£o
    confianca = Column(String(10), nullable=False, default="baixa")
    observacoes = Column(Text, nullable=True)
    
    # Linhagem (rastreabilidade)
    fonte_pdf_url = Column(String(500), nullable=False)
    fonte_pdf_hash = Column(String(64), nullable=False)
    data_extracao = Column(DateTime, nullable=False, default=datetime.utcnow)
    
    # Constraint: sÃ³ pode existir um registro por empresa+trimestre
    __table_args__ = (
        UniqueConstraint("empresa", "ano", "trimestre", name="uq_empresa_periodo"),
        Index("idx_empresa_ano", "empresa", "ano"),
    )
    
    def __repr__(self):
        return f"<DadosOperacionais {self.empresa} {self.trimestre}T{self.ano}>"


class PdfCatalog(Base):
    """
    CatÃ¡logo de PDFs processados.
    
    Registra cada PDF que passou pelo pipeline â€” seja com sucesso ou erro.
    O hash SHA-256 Ã© a chave de idempotÃªncia: se jÃ¡ existe, nÃ£o processa de novo.
    """
    __tablename__ = "pdf_catalog"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # IdentificaÃ§Ã£o do PDF
    pdf_hash = Column(String(64), nullable=False, unique=True, index=True)
    pdf_url = Column(String(500), nullable=False)
    empresa = Column(String(50), nullable=True)
    
    # Status do processamento
    processado = Column(Boolean, nullable=False, default=False)
    sucesso = Column(Boolean, nullable=True)  # null = pendente
    erro_mensagem = Column(Text, nullable=True)
    
    # Timestamps
    data_deteccao = Column(DateTime, nullable=False, default=datetime.utcnow)
    data_processamento = Column(DateTime, nullable=True)
    
    def __repr__(self):
        status = "âœ“" if self.sucesso else ("âœ—" if self.sucesso is False else "?")
        return f"<PdfCatalog {status} {self.empresa} {self.pdf_hash[:8]}...>"


class DataLineage(Base):
    """
    Registro de linhagem detalhado.
    
    Associa cada linha da tabela principal ao PDF de origem.
    Permite rastrear: "Este dado de Vendas da MRV 3T25 veio de qual PDF?"
    """
    __tablename__ = "data_lineage"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # ReferÃªncia ao dado principal
    dados_operacionais_id = Column(Integer, nullable=False, index=True)
    
    # ReferÃªncia ao PDF de origem
    pdf_catalog_id = Column(Integer, nullable=False)
    pdf_hash = Column(String(64), nullable=False)
    pdf_url = Column(String(500), nullable=False)
    
    # Contexto da extraÃ§Ã£o
    paginas_extraidas = Column(String(100), nullable=True)  # ex: "1,3,4"
    modelo_llm = Column(String(50), nullable=True)         # ex: "gemini-2.5-flash"
    prompt_versao = Column(String(20), nullable=True)       # ex: "v1.2"
    
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)
```

---

## OperaÃ§Ãµes do CatÃ¡logo (`catalog/catalog_db.py`)

```python
# catalog/catalog_db.py

import logging
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager
from typing import Optional
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from .models import Base, PdfCatalog, DadosOperacionaisDB, DataLineage

logger = logging.getLogger(__name__)

# Path do banco SQLite
DB_PATH = Path("data/catalog.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# Engine e Session
engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},  # NecessÃ¡rio para SQLite
    echo=False,  # True para debug SQL
)
SessionLocal = sessionmaker(bind=engine)


def init_db():
    """Cria todas as tabelas se nÃ£o existirem. Chame na inicializaÃ§Ã£o."""
    Base.metadata.create_all(engine)
    logger.info(f"Banco inicializado: {DB_PATH}")


@contextmanager
def get_session():
    """Context manager para sessÃµes do banco."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ============================================================
# IDEMPOTÃŠNCIA
# ============================================================

def is_hash_known(pdf_hash: str) -> bool:
    """
    Verifica se este PDF jÃ¡ foi processado anteriormente.
    
    Esta Ã© a FUNÃ‡ÃƒO MAIS IMPORTANTE do pipeline:
    garante que o mesmo PDF nÃ£o seja processado duas vezes
    (evitando custo duplo de API e dados duplicados).
    """
    with get_session() as session:
        exists = session.query(PdfCatalog).filter(
            PdfCatalog.pdf_hash == pdf_hash,
            PdfCatalog.sucesso == True
        ).first()
        return exists is not None


def register_pdf_detected(pdf_hash: str, pdf_url: str, empresa: str) -> int:
    """Registra que um PDF foi detectado (ainda nÃ£o processado)."""
    with get_session() as session:
        # Verifica se jÃ¡ existe (pode ter sido detectado antes mas nÃ£o processado)
        existing = session.query(PdfCatalog).filter(
            PdfCatalog.pdf_hash == pdf_hash
        ).first()
        
        if existing:
            return existing.id
        
        entry = PdfCatalog(
            pdf_hash=pdf_hash,
            pdf_url=pdf_url,
            empresa=empresa,
            processado=False,
            data_deteccao=datetime.utcnow(),
        )
        session.add(entry)
        session.flush()
        return entry.id


def mark_pdf_processing_success(pdf_hash: str):
    """Marca PDF como processado com sucesso."""
    with get_session() as session:
        entry = session.query(PdfCatalog).filter(
            PdfCatalog.pdf_hash == pdf_hash
        ).first()
        if entry:
            entry.processado = True
            entry.sucesso = True
            entry.data_processamento = datetime.utcnow()


def mark_pdf_processing_failed(pdf_hash: str, error_message: str):
    """Marca PDF como falha (serÃ¡ reprocessado no prÃ³ximo ciclo)."""
    with get_session() as session:
        entry = session.query(PdfCatalog).filter(
            PdfCatalog.pdf_hash == pdf_hash
        ).first()
        if entry:
            entry.processado = True
            entry.sucesso = False
            entry.erro_mensagem = error_message[:1000]  # Trunca erros longos
            entry.data_processamento = datetime.utcnow()


# ============================================================
# SALVAMENTO DE DADOS
# ============================================================

def save_or_update_dados(
    dados_dict: dict,
    pdf_catalog_id: int,
    paginas_extraidas: list[int],
    modelo_llm: str = "gemini-2.5-flash",
    prompt_versao: str = "v1.0",
) -> int:
    """
    Salva os dados operacionais no banco.
    
    Se jÃ¡ existe um registro para (empresa, ano, trimestre),
    ATUALIZA com os novos dados (os dados mais recentes prevalecem).
    
    Retorna o ID do registro salvo.
    """
    with get_session() as session:
        # Verifica se jÃ¡ existe registro para este perÃ­odo
        existing = session.query(DadosOperacionaisDB).filter(
            DadosOperacionaisDB.empresa == dados_dict["empresa"],
            DadosOperacionaisDB.ano == dados_dict["ano"],
            DadosOperacionaisDB.trimestre == dados_dict["trimestre"],
        ).first()
        
        if existing:
            # Atualiza registro existente
            logger.info(
                f"Atualizando registro existente: "
                f"{dados_dict['empresa']} {dados_dict['trimestre']}T{dados_dict['ano']}"
            )
            for key, value in dados_dict.items():
                if hasattr(existing, key):
                    setattr(existing, key, value)
            dados_id = existing.id
        else:
            # Cria novo registro
            record = DadosOperacionaisDB(**{
                k: v for k, v in dados_dict.items()
                if hasattr(DadosOperacionaisDB, k)
            })
            session.add(record)
            session.flush()
            dados_id = record.id
            logger.info(
                f"Novo registro salvo: "
                f"{dados_dict['empresa']} {dados_dict['trimestre']}T{dados_dict['ano']}"
            )
        
        # Registra linhagem
        lineage = DataLineage(
            dados_operacionais_id=dados_id,
            pdf_catalog_id=pdf_catalog_id,
            pdf_hash=dados_dict["fonte_pdf_hash"],
            pdf_url=dados_dict["fonte_pdf_url"],
            paginas_extraidas=",".join(map(str, paginas_extraidas)),
            modelo_llm=modelo_llm,
            prompt_versao=prompt_versao,
        )
        session.add(lineage)
        
        return dados_id


# ============================================================
# QUERIES PARA A API
# ============================================================

def query_conjuntura(
    empresa: Optional[str] = None,
    ano: Optional[int] = None,
    trimestre: Optional[int] = None,
) -> list[DadosOperacionaisDB]:
    """Query principal para o endpoint /api/conjuntura."""
    with get_session() as session:
        query = session.query(DadosOperacionaisDB)
        
        if empresa:
            query = query.filter(DadosOperacionaisDB.empresa == empresa)
        if ano:
            query = query.filter(DadosOperacionaisDB.ano == ano)
        if trimestre:
            query = query.filter(DadosOperacionaisDB.trimestre == trimestre)
        
        return query.order_by(
            DadosOperacionaisDB.ano.desc(),
            DadosOperacionaisDB.trimestre.desc(),
            DadosOperacionaisDB.empresa.asc(),
        ).all()
```

---

## Script de InicializaÃ§Ã£o e DiagnÃ³stico

```python
# catalog/diagnostico_db.py â€” execute para ver o estado do banco

from catalog.catalog_db import init_db, get_session
from catalog.models import PdfCatalog, DadosOperacionaisDB

def diagnosticar():
    """Exibe um resumo do estado do banco de dados."""
    init_db()
    
    with get_session() as session:
        total_pdfs = session.query(PdfCatalog).count()
        pdfs_ok = session.query(PdfCatalog).filter(PdfCatalog.sucesso == True).count()
        pdfs_erro = session.query(PdfCatalog).filter(PdfCatalog.sucesso == False).count()
        total_dados = session.query(DadosOperacionaisDB).count()
        
        print(f"\n{'='*50}")
        print(f"CATÃLOGO DE DADOS â€” Status do Banco")
        print(f"{'='*50}")
        print(f"PDFs detectados total:    {total_pdfs}")
        print(f"PDFs processados (âœ“):     {pdfs_ok}")
        print(f"PDFs com erro (âœ—):        {pdfs_erro}")
        print(f"Registros de dados:       {total_dados}")
        print(f"{'='*50}")
        
        # Dados por empresa
        dados = session.query(DadosOperacionaisDB).order_by(
            DadosOperacionaisDB.empresa,
            DadosOperacionaisDB.ano.desc(),
            DadosOperacionaisDB.trimestre.desc()
        ).all()
        
        if dados:
            print(f"\nDados por empresa:")
            for d in dados:
                print(
                    f"  {d.empresa:15s} {d.trimestre}T{d.ano} | "
                    f"LanÃ§: {d.lancamentos_unidades or 'N/A':>6} un | "
                    f"Vend: {d.vendas_unidades or 'N/A':>6} un | "
                    f"Conf: {d.confianca}"
                )

if __name__ == "__main__":
    diagnosticar()
```

---

## Testando o CatÃ¡logo

```python
# teste_catalogo.py
from catalog.catalog_db import init_db, is_hash_known, register_pdf_detected, mark_pdf_processing_success

init_db()

# Simula um PDF novo
hash_teste = "a" * 64
url_teste = "https://ri.mrv.com.br/previa_3t25.pdf"

print(f"Hash conhecido antes: {is_hash_known(hash_teste)}")  # False

register_pdf_detected(hash_teste, url_teste, "MRV")
mark_pdf_processing_success(hash_teste)

print(f"Hash conhecido depois: {is_hash_known(hash_teste)}")  # True
print("âœ… IdempotÃªncia funcionando!")
```

---

## PrÃ³ximos Passos

Com o catÃ¡logo implementado, vÃ¡ para:
- **SKILL_06_API_REST.md** â€” criar os endpoints FastAPI para consultar os dados

