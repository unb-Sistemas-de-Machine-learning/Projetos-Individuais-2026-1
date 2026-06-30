import hashlib
from sqlalchemy.orm import Session
from app.database.models import DocumentoCatalogo


def calcular_hash(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def ja_processado(hash_doc: str, db: Session) -> bool:
    return db.query(DocumentoCatalogo).filter_by(hash_documento=hash_doc).first() is not None


def registrar_no_catalogo(
    db: Session,
    hash_doc: str,
    url: str,
    empresa: str,
    status: str = "processado",
    erro_detalhe: str | None = None,
) -> DocumentoCatalogo:
    entrada = DocumentoCatalogo(
        hash_documento=hash_doc,
        url=url,
        empresa=empresa,
        status=status,
        erro_detalhe=erro_detalhe,
    )
    db.add(entrada)
    db.commit()
    db.refresh(entrada)
    return entrada
