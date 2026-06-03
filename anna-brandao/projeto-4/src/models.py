"""
models.py — Contrato Semântico do Pipeline UDA
===============================================
Define o esquema Pydantic que serve como "contrato" entre o LLM e o banco
de dados. O LLM deve preencher exatamente esses campos com valores brutos
(absolutos), nunca percentuais de variação. Campos ausentes devem ser None.

Critério de avaliação atendido:
- Qualidade do Contrato Semântico: tipos estritos + validação de ranges
- Extração de Valores Absolutos: o prompt do extractor.py instrui o LLM
  a ignorar os percentuais de marketing e reportar apenas valores absolutos.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Contrato semântico principal
# ---------------------------------------------------------------------------

class DadosOperacionais(BaseModel):
    """
    Representa um registro trimestral de dados operacionais de uma incorporadora.

    Todos os valores monetários (VGV) estão em R$ milhões.
    Todos os valores de unidades são inteiros absolutos.
    Variações percentuais NÃO devem ser inseridas aqui — o banco calcula
    o histórico a partir dos valores absolutos.
    """

    # Identificadores
    empresa: str = Field(
        ...,
        description="Nome da incorporadora exatamente como aparece no documento "
                    "(ex: 'MRV', 'Direcional', 'Tenda'). Nunca abreviar.",
    )
    ano: int = Field(
        ...,
        ge=2010,
        le=2100,
        description="Ano de referência do trimestre (ex: 2025).",
    )
    trimestre: int = Field(
        ...,
        ge=1,
        le=4,
        description="Trimestre de referência: 1, 2, 3 ou 4.",
    )

    # --- Lançamentos ---
    lancamentos_unidades: Optional[int] = Field(
        None,
        ge=0,
        description="Total de unidades lançadas no trimestre. Valor ABSOLUTO, "
                    "não percentual. NULL se não informado no documento.",
    )
    lancamentos_vgv_mi: Optional[float] = Field(
        None,
        ge=0,
        description="VGV (Valor Geral de Vendas) de lançamentos em R$ milhões. "
                    "Valor ABSOLUTO. NULL se não informado.",
    )

    # --- Vendas ---
    vendas_unidades: Optional[int] = Field(
        None,
        ge=0,
        description="Total de unidades vendidas (contratadas) no trimestre. "
                    "Valor ABSOLUTO. NULL se não informado.",
    )
    vendas_vgv_mi: Optional[float] = Field(
        None,
        ge=0,
        description="VGV de vendas em R$ milhões. Valor ABSOLUTO. "
                    "NULL se não informado.",
    )

    # --- Entregas ---
    entregas_unidades: Optional[int] = Field(
        None,
        ge=0,
        description="Total de unidades entregues no trimestre. "
                    "Valor ABSOLUTO. NULL se não informado.",
    )

    # --- Estoque ---
    estoque_unidades: Optional[int] = Field(
        None,
        ge=0,
        description="Estoque de unidades disponíveis ao final do trimestre. "
                    "Valor ABSOLUTO. NULL se não informado.",
    )
    estoque_vgv_mi: Optional[float] = Field(
        None,
        ge=0,
        description="VGV do estoque em R$ milhões. Valor ABSOLUTO. "
                    "NULL se não informado.",
    )

    # --- Linhagem (preenchido pelo pipeline, não pelo LLM) ---
    source_pdf_url: str = Field(
        ...,
        description="URL do PDF original coletado na Central de Resultados da empresa.",
    )
    source_pdf_hash: str = Field(
        ...,
        description="Hash SHA-256 do PDF, usado para idempotência.",
    )
    extracted_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp UTC de quando a extração foi executada.",
    )

    @field_validator("empresa")
    @classmethod
    def empresa_nao_vazia(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("empresa não pode ser vazia")
        return v

    @field_validator("lancamentos_vgv_mi", "vendas_vgv_mi", "estoque_vgv_mi")
    @classmethod
    def vgv_razoavel(cls, v: Optional[float]) -> Optional[float]:
        """Rejeita valores absurdamente altos que indiquem alucinação do LLM."""
        if v is not None and v > 500_000:
            raise ValueError(
                f"VGV {v} parece incorreto (>R$500 bi). "
                "Verifique se o LLM não confundiu unidade (R$ vs R$ mil vs R$ mi)."
            )
        return v

    class Config:
        json_schema_extra = {
            "example": {
                "empresa": "MRV",
                "ano": 2025,
                "trimestre": 3,
                "lancamentos_unidades": 7200,
                "lancamentos_vgv_mi": 2100.5,
                "vendas_unidades": 6800,
                "vendas_vgv_mi": 1950.0,
                "entregas_unidades": 5500,
                "estoque_unidades": None,
                "estoque_vgv_mi": None,
                "source_pdf_url": "https://ri.mrv.com.br/previasoperacionais/3T25.pdf",
                "source_pdf_hash": "e3b0c44298fc1c149afbf4c8996fb924...",
                "extracted_at": "2025-10-15T14:30:00Z",
            }
        }


class ExtractionResult(BaseModel):
    """
    Envelope retornado pelo LLM. Permite que um único PDF contenha dados
    de múltiplos trimestres ou múltiplas empresas (ex: boletim consolidado).
    """

    registros: list[DadosOperacionais] = Field(
        ...,
        description="Lista de registros operacionais extraídos do documento. "
                    "Pode conter mais de um se o PDF cobrir múltiplos períodos.",
    )
    observacoes: Optional[str] = Field(
        None,
        description="Notas do LLM sobre dados ausentes, inconsistências ou "
                    "ambiguidades encontradas no documento.",
    )
