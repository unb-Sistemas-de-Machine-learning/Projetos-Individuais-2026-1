"""Aplicação FastAPI."""
from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="UDA Pipeline — Prévias Operacionais",
    description=(
        "Pipeline de Análise de Dados Não-Estruturados para extração automática "
        "de Prévias Operacionais Trimestrais das incorporadoras brasileiras.\n\n"
        "**Empresas monitoradas:** MRV · Direcional · Cury\n\n"
        "**Tecnologias:** Python 3.12 · Groq/LLaMA 3 · Instructor · PyMuPDF · PostgreSQL · FastAPI"
    ),
    version="1.0.0",
)

app.include_router(router)
