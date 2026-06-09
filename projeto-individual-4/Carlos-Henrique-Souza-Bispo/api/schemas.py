from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class EmpresaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    empresa: str
    ano: int
    trimestre: str

    lancamentos_unidades: int | None
    lancamentos_vgv_milhoes: float | None
    vendas_unidades: int | None
    vendas_vgv_milhoes: float | None
    vso_percentual: float | None
    estoque_unidades: int | None

    fonte_pdf_url: str | None
    fonte_pdf_hash: str | None
    data_extracao: datetime


class ConjunturaResponse(BaseModel):
    total: int
    filtros_aplicados: dict[str, Any]
    dados: list[EmpresaResponse]

    total_lancamentos_unidades: int | None
    total_vendas_unidades: int | None
    total_lancamentos_vgv_milhoes: float | None
    total_vendas_vgv_milhoes: float | None


class PdfStatusResponse(BaseModel):
    empresa: str
    pdf_url: str
    pdf_hash: str
    sucesso: bool | None
    erro: str | None
    data_processamento: datetime | None

