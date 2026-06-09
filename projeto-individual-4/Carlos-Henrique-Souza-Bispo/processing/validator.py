from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

logger = logging.getLogger(__name__)

CompanyConfidence = Literal["alta", "media", "baixa"]

NORMALIZE_COMPANY_MAP = {
    "mrv engenharia": "MRV",
    "mrv": "MRV",
    "cury construtora": "Cury",
    "cury": "Cury",
    "construtora tenda": "Tenda",
    "tenda": "Tenda",
    "plano e plano": "Plano&Plano",
    "plano & plano": "Plano&Plano",
    "plano&plano": "Plano&Plano",
    "plano plano": "Plano&Plano",
    "direcional engenharia": "Direcional",
    "direcional": "Direcional",
    "pacaembu construtora": "Pacaembu",
    "pacaembu": "Pacaembu",
    "consolidado": "Consolidado",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_company_name(value: str) -> str:
    value = str(value or "").strip()
    return NORMALIZE_COMPANY_MAP.get(value.lower(), value)


class DadosOperacionais(BaseModel):
    """Contrato semantico dos dados extraidos pelo LLM."""

    model_config = ConfigDict(extra="ignore")

    empresa: str = Field(description="Nome normalizado da incorporadora")
    ano: int = Field(ge=2020, le=2030, description="Ano de referencia")
    trimestre: int = Field(ge=1, le=4, description="Trimestre de referencia")

    lancamentos_unidades: int | None = Field(default=None, ge=0)
    lancamentos_vgv_milhoes: float | None = Field(default=None, ge=0.0)
    vendas_unidades: int | None = Field(default=None, ge=0)
    vendas_vgv_milhoes: float | None = Field(default=None, ge=0.0)
    vso_percentual: float | None = Field(default=None, ge=0.0, le=100.0)
    estoque_unidades: int | None = Field(default=None, ge=0)

    confianca: CompanyConfidence = Field(default="baixa")
    observacoes: str | None = Field(default=None, max_length=500)

    fonte_pdf_url: str = Field(description="URL do PDF original")
    fonte_pdf_hash: str = Field(min_length=64, max_length=64, description="SHA-256 do PDF")
    data_extracao: datetime = Field(default_factory=utc_now)

    @field_validator("empresa")
    @classmethod
    def normalize_empresa(cls, value: str) -> str:
        normalized = normalize_company_name(value)
        if not normalized:
            raise ValueError("empresa nao pode ser vazia")
        return normalized

    @field_validator("fonte_pdf_hash")
    @classmethod
    def validate_hash(cls, value: str) -> str:
        value = value.strip().lower()
        if not all(char in "0123456789abcdef" for char in value):
            raise ValueError("fonte_pdf_hash precisa ser SHA-256 hexadecimal")
        return value

    @field_validator("lancamentos_vgv_milhoes", "vendas_vgv_milhoes")
    @classmethod
    def warn_vgv_range(cls, value: float | None) -> float | None:
        if value is not None and value > 0 and (value < 1.0 or value > 20000.0):
            logger.warning("VGV fora do intervalo esperado em milhoes: %s", value)
        return value

    @model_validator(mode="after")
    def validate_internal_consistency(self) -> DadosOperacionais:
        if (
            self.vendas_unidades
            and self.lancamentos_unidades
            and self.vendas_unidades > self.lancamentos_unidades * 3
        ):
            logger.warning(
                "[%s] vendas (%s) muito acima dos lancamentos (%s)",
                self.empresa,
                self.vendas_unidades,
                self.lancamentos_unidades,
            )
        return self


def validate_llm_output(raw_data: dict, pdf_url: str, pdf_hash: str) -> DadosOperacionais | None:
    """Valida a resposta bruta do LLM e injeta campos de linhagem."""
    try:
        payload = dict(raw_data)
        payload["fonte_pdf_url"] = pdf_url
        payload["fonte_pdf_hash"] = pdf_hash
        dados = DadosOperacionais(**payload)
        logger.info("Validacao OK: %s %sT%s", dados.empresa, dados.trimestre, dados.ano)
        return dados
    except Exception as exc:
        logger.error("Validacao Pydantic falhou: %s", exc)
        logger.debug("Dados recebidos: %s", raw_data)
        return None


def to_db_dict(dados: DadosOperacionais) -> dict:
    """Converte o modelo Pydantic para payload persistivel no catalogo."""
    return dados.model_dump(mode="python")

