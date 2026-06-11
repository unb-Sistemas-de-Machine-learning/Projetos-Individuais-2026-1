# api.py 
import sqlite3
from fastapi import FastAPI, Query, HTTPException
from typing import List, Optional
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv() # Carrega variáveis de ambiente do arquivo .env

app = FastAPI(
    title="Ministério das Cidades - API de Conjuntura Habitacional",
    description="Serviço de fornecimento de dados estruturados a partir de relatórios não estruturados de RI."
)

class MetricaResponse(BaseModel):
    id: int
    empresa: str
    ano: int
    trimestre: int
    unidades_vendidas: Optional[int]
    unidades_lancadas: Optional[int]
    receita_liquida: Optional[float]
    estoque_liquido: Optional[int]
    m2_vendido: Optional[float]
    pdf_url: str
    data_processamento: str

@app.get("/api/conjuntura", response_model=List[MetricaResponse])
def obter_dados_conjuntura(
    empresa: Optional[str] = Query(None, description="Filtrar por nome da incorporadora"),
    ano: Optional[int] = Query(None, description="Filtrar por ano específico"),
    trimestre: Optional[int] = Query(None, description="Filtrar por trimestre (1, 2, 3, 4)")
):
    conn = sqlite3.connect('dados_uda.db')
    cursor = conn.cursor()
    
    # Construção dinâmica da query SQL segura
    query = "SELECT id, empresa, ano, trimestre, unidades_vendidas, unidades_lancadas, receita_liquida, estoque_liquido, m2_vendido, pdf_url, data_processamento FROM metricas WHERE 1=1"
    params = []
    
    if empresa:
        query += " AND empresa = ?"
        params.append(empresa)
    if ano:
        query += " AND ano = ?"
        params.append(ano)
    if trimestre:
        query += " AND trimestre = ?"
        params.append(trimestre)
        
    query += " ORDER BY ano DESC, trimestre DESC"
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    
    resultado = []
    for r in rows:
        resultado.append(MetricaResponse(
            id=r[0], empresa=r[1], ano=r[2], trimestre=r[3],
            unidades_vendidas=r[4], unidades_lancadas=r[5], receita_liquida=r[6],
            estoque_liquido=r[7], m2_vendido=r[8], pdf_url=r[9], data_processamento=r[10]
        ))
        
    return resultado

@app.get("/")
def raiz():
    return {"status": "Online", "documentacao": "/docs"}