"""
api.py — Camada de Serviço REST
Serve os dados extraídos para o Boletim de Conjuntura.

Rodar: uvicorn api:app --reload
"""
import sqlite3
from fastapi import FastAPI, HTTPException, Query
from typing import Optional

app = FastAPI(
    title="API Conjuntura Habitacional",
    description="Pipeline UDA — Ministério das Cidades",
    version="1.0.0"
)

DB_PATH = "data/catalogo.db"


def get_con():
    return sqlite3.connect(DB_PATH)


# ─── Endpoint principal ────────────────────────────────────────────────────────

@app.get("/api/conjuntura")
def conjuntura(
    empresa: Optional[str] = Query(None, description="Nome da empresa (ex: MRV)"),
    ano: Optional[int] = Query(None, description="Ano (ex: 2025)"),
    trimestre: Optional[int] = Query(None, description="Trimestre 1-4"),
):
    """
    Retorna lançamentos e vendas filtrados por empresa e/ou período.
    Exemplo: GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3
    """
    con = get_con()
    con.row_factory = sqlite3.Row

    filtros_l, filtros_v, params = [], [], []

    if empresa:
        filtros_l.append("l.empresa = ?")
        filtros_v.append("v.empresa = ?")
        params.append(empresa)
    if ano:
        filtros_l.append("l.ano = ?")
        filtros_v.append("v.ano = ?")
        params.append(ano)
    if trimestre:
        filtros_l.append("l.trimestre = ?")
        filtros_v.append("v.trimestre = ?")
        params.append(trimestre)

    where_l = ("WHERE " + " AND ".join(filtros_l)) if filtros_l else ""
    where_v = ("WHERE " + " AND ".join(filtros_v)) if filtros_v else ""

    lancamentos = con.execute(f"""
        SELECT l.empresa, l.ano, l.trimestre,
               l.var_trimestre_anterior, l.var_mesmo_trimestre_ano_anterior,
               l.var_acumulado_9m_ano_anterior, l.var_acumulado_9m_ano_atual,
               c.arquivo, c.fonte_url
        FROM lancamentos l
        JOIN catalogo c ON c.id = l.catalogo_id
        {where_l}
        ORDER BY l.ano, l.trimestre, l.empresa
    """, params).fetchall()

    vendas = con.execute(f"""
        SELECT v.empresa, v.ano, v.trimestre,
               v.var_trimestre_anterior, v.var_mesmo_trimestre_ano_anterior,
               v.var_acumulado_9m_ano_anterior, v.var_acumulado_9m_ano_atual,
               c.arquivo, c.fonte_url
        FROM vendas v
        JOIN catalogo c ON c.id = v.catalogo_id
        {where_v}
        ORDER BY v.ano, v.trimestre, v.empresa
    """, params).fetchall()

    con.close()

    if not lancamentos and not vendas:
        raise HTTPException(status_code=404, detail="Nenhum dado encontrado para os filtros informados.")

    return {
        "filtros": {"empresa": empresa, "ano": ano, "trimestre": trimestre},
        "lancamentos": [dict(r) for r in lancamentos],
        "vendas": [dict(r) for r in vendas],
    }


# ─── Endpoint de catálogo (linhagem) ──────────────────────────────────────────

@app.get("/api/catalogo")
def catalogo():
    """Lista todos os PDFs processados com linhagem completa."""
    con = get_con()
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM catalogo ORDER BY processado_em DESC").fetchall()
    con.close()
    return [dict(r) for r in rows]


# ─── Endpoint para ingestão manual de um PDF ──────────────────────────────────

@app.post("/api/processar")
def processar(arquivo: str, fonte_url: str = ""):
    """
    Dispara o pipeline para um PDF já salvo na pasta pdfs/.
    Body: arquivo=nome_do_arquivo.pdf&fonte_url=https://...
    """
    import os
    from extractor import processar_pdf, init_db
    caminho = os.path.join("pdfs", arquivo)
    if not os.path.exists(caminho):
        raise HTTPException(status_code=404, detail=f"Arquivo não encontrado: {caminho}")
    init_db()
    processar_pdf(caminho, fonte_url)
    return {"status": "ok", "arquivo": arquivo}
