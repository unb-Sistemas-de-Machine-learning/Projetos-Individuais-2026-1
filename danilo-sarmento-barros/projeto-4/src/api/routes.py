from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from src.core.database import get_db
from src.core.models import Conjuntura, Documento
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter()

class ConjunturaResponse(BaseModel):
    empresa: str
    ano: int
    trimestre: int
    url_origem: str
    lancamentos_vgv: Optional[float]
    vendas_liquidas: Optional[float]

    class Config:
        from_attributes = True

@router.get("/conjuntura", response_model=List[ConjunturaResponse])
def get_conjuntura(empresa: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Conjuntura).join(Documento)
    if empresa:
        query = query.filter(Documento.empresa.ilike(f"%{empresa}%"))
    
    return [
        ConjunturaResponse(
            empresa=item.documento.empresa, ano=item.documento.ano,
            trimestre=item.documento.trimestre, url_origem=item.documento.url_origem,
            lancamentos_vgv=item.lancamentos_vgv, vendas_liquidas=item.vendas_liquidas
        ) for item in query.all()
    ]

class IngestionRequest(BaseModel):
    url: str
    empresa: str
    ano: int
    trimestre: int

@router.post("/ingest")
def trigger_ingestion(request: IngestionRequest, db: Session = Depends(get_db)):
    from src.pipeline import process_pdf_url
    try:
        status = process_pdf_url(request.url, request.empresa, request.ano, request.trimestre, db)
        return {"message": f"Pipeline finalizado com status: {status}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
