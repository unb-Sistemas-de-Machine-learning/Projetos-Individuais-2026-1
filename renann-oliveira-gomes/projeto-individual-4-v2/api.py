from fastapi import FastAPI
from typing import List, Optional
from database import init_db, query_conjuntura
from contract import RegistroConjuntura

app = FastAPI(title="API Conjuntura Habitacional - Ministério das Cidades")


@app.on_event("startup")
def _startup():
    init_db()


@app.get("/api/conjuntura", response_model=List[RegistroConjuntura])
def get_conjuntura(
    empresa: Optional[str] = None,
    ano: Optional[int] = None,
    trimestre: Optional[int] = None,
):
    return query_conjuntura(empresa=empresa, ano=ano, trimestre=trimestre)
