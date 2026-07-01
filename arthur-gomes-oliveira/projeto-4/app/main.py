import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

from app.database.session import init_db
from app.api.routes import router

load_dotenv()

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Pipeline UDA — Setor Habitacional",
    description="API para consulta de dados operacionais extraídos de prévias de construtoras.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok"}
