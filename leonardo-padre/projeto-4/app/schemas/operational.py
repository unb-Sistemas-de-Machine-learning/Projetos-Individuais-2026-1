"""Contrato semântico para extração de métricas operacionais."""
from datetime import datetime, timezone

from pydantic import BaseModel, Field


class MetricasOperacionais(BaseModel):
    """
    Extração estruturada de uma Prévia Operacional Trimestral.
    Valores monetários em R$ milhões. Campos ausentes retornam None.
    Nunca inferir ou inventar valores.
    """
    empresa: str = Field(description="Nome da incorporadora conforme consta no documento.")
    ano: int = Field(description="Ano de referência (ex: 2025).")
    trimestre: int = Field(description="Trimestre de referência, inteiro de 1 a 4.")

    lancamentos_unidades: int | None = Field(default=None, description="Unidades lançadas no trimestre.")
    lancamentos_vgv_mi: float | None = Field(default=None, description="VGV de lançamentos em R$ milhões.")
    vendas_unidades: int | None = Field(default=None, description="Unidades vendidas líquidas no trimestre.")
    vendas_vgv_mi: float | None = Field(default=None, description="VGV de vendas líquidas em R$ milhões.")
    entregas_unidades: int | None = Field(default=None, description="Unidades entregues no trimestre.")
    estoque_unidades: int | None = Field(default=None, description="Estoque total de unidades ao final do trimestre.")
    estoque_vgv_mi: float | None = Field(default=None, description="VGV do estoque em R$ milhões.")
    vso: float | None = Field(default=None, description="VSO como decimal (ex: 0.18 para 18%).")

    source_pdf_url: str = Field(description="URL do PDF de origem.")
    source_pdf_hash: str = Field(description="SHA-256 do arquivo PDF.")
    extracted_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Timestamp UTC da extração.",
    )
    pagina_origem: int | None = Field(default=None, description="Página onde a tabela principal foi encontrada.")
