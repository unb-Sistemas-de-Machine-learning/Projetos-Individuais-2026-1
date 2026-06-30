from sqlalchemy.orm import Session
from app.database.models import DadoOperacional, DocumentoCatalogo
from app.pipeline.contracts import PreviewOperacional


def status_extracao(dado: PreviewOperacional) -> str:
    return "dados_incompletos" if dado.dados_incompletos else "processado"


def salvar_dado_operacional(db: Session, dado: PreviewOperacional) -> DadoOperacional:
    registro = DadoOperacional(
        empresa=dado.empresa,
        ano=dado.ano,
        trimestre=dado.trimestre.value,
        vendas_contratadas=dado.vendas_contratadas,
        unidades_vendidas=dado.unidades_vendidas,
        vso=dado.vso,
        lancamentos_valor=dado.lancamentos_valor,
        unidades_lancadas=dado.unidades_lancadas,
        estoque_valor=dado.estoque_valor,
        unidades_estoque=dado.unidades_estoque,
        fonte_url=dado.fonte_url,
        hash_documento=dado.hash_documento,
    )
    db.add(registro)
    db.commit()
    db.refresh(registro)
    return registro


def consultar_dados(
    db: Session,
    empresa: str | None = None,
    ano: int | None = None,
    trimestre: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> tuple[int, list[DadoOperacional]]:
    query = db.query(DadoOperacional)
    if empresa:
        query = query.filter(DadoOperacional.empresa.ilike(f"%{empresa}%"))
    if ano:
        query = query.filter(DadoOperacional.ano == ano)
    if trimestre:
        query = query.filter(DadoOperacional.trimestre == trimestre)
    total = query.count()
    registros = query.offset((page - 1) * limit).limit(limit).all()
    return total, registros


def buscar_dado_por_id(db: Session, id: int) -> DadoOperacional | None:
    return db.query(DadoOperacional).filter(DadoOperacional.id == id).first()


def listar_catalogo(db: Session, page: int = 1, limit: int = 20) -> tuple[int, list[DocumentoCatalogo]]:
    query = db.query(DocumentoCatalogo).order_by(DocumentoCatalogo.data_processamento.desc())
    total = query.count()
    registros = query.offset((page - 1) * limit).limit(limit).all()
    return total, registros
