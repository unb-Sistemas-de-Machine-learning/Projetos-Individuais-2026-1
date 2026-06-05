"""FastAPI application entry point."""
from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="UDA Pipeline — Prévias Operacionais",
    description=(
        "Pipeline de análise de dados não-estruturados para extração automática "
        "de Prévias Operacionais Trimestrais das incorporadoras brasileiras."
    ),
    version="1.0.0",
)

app.include_router(router)
