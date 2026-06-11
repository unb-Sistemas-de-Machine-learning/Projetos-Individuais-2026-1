"""
models.py — Contrato Semântico (Pydantic)
Define e valida a estrutura dos dados extraídos pelo LLM.
"""
from pydantic import BaseModel, field_validator
from typing import Optional


class VariacaoMetrica(BaseModel):
    var_trimestre_anterior: Optional[float] = None
    var_mesmo_trimestre_ano_anterior: Optional[float] = None
    var_acumulado_9m_ano_anterior: Optional[float] = None
    var_acumulado_9m_ano_atual: Optional[float] = None

    @field_validator("*", mode="before")
    @classmethod
    def coerce_percent(cls, v):
        """Aceita strings como '-32%' ou '-32' e converte para float."""
        if isinstance(v, str):
            v = v.replace("%", "").replace("+", "").strip()
            return float(v) if v not in ("", "null", "None") else None
        return v


class PreviewOperacional(BaseModel):
    empresa: str
    ano: int
    trimestre: int
    lancamentos: Optional[VariacaoMetrica] = None
    vendas: Optional[VariacaoMetrica] = None

    @field_validator("trimestre")
    @classmethod
    def trimestre_valido(cls, v):
        if v not in (1, 2, 3, 4):
            raise ValueError(f"Trimestre inválido: {v}")
        return v

    @field_validator("ano")
    @classmethod
    def ano_valido(cls, v):
        if not (2000 <= v <= 2100):
            raise ValueError(f"Ano inválido: {v}")
        return v
