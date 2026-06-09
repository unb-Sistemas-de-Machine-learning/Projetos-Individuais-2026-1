from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum
from datetime import datetime


class Trimestre(str, Enum):
    T1 = "1T"
    T2 = "2T"
    T3 = "3T"
    T4 = "4T"


class ResultadoExtracao(BaseModel):
    """Contrato semântico para métricas operacionais de incorporadoras."""

    empresa: str = Field(..., description="Nome da incorporadora (ex: MRV, Cury, Tenda)")
    ano: int = Field(..., ge=2000, le=2100, description="Ano de referência")
    trimestre: Trimestre = Field(..., description="Trimestre de referência")

    # === LANÇAMENTOS ===
    lancamentos_vgv_milhoes: Optional[float] = Field(
        None,
        description="VGV de lançamentos em R$ milhões. NULL se não informado.",
    )
    lancamentos_unidades: Optional[int] = Field(
        None,
        description="Número absoluto de unidades lançadas. NULL se não informado.",
    )

    # === VENDAS CONTRATADAS ===
    vendas_vgv_milhoes: Optional[float] = Field(
        None,
        description="VGV de vendas contratadas em R$ milhões. NULL se não informado.",
    )
    vendas_unidades: Optional[int] = Field(
        None,
        description="Número absoluto de unidades vendidas/contratadas. NULL se não informado.",
    )

    # === VSO ===
    vso_percentual: Optional[float] = Field(
        None,
        description="Velocidade de Vendas sobre Oferta em %. NULL se não informado.",
    )

    # === ESTOQUE ===
    estoque_vgv_milhoes: Optional[float] = Field(
        None,
        description="VGV do estoque disponível em R$ milhões. NULL se não informado.",
    )
    estoque_unidades: Optional[int] = Field(
        None,
        description="Número de unidades em estoque. NULL se não informado.",
    )

    # === LANDBANK ===
    landbank_vgv_milhoes: Optional[float] = Field(
        None,
        description="VGV do banco de terrenos (landbank) em R$ milhões. NULL se não informado.",
    )

    # === ENTREGAS ===
    entregas_unidades: Optional[int] = Field(
        None,
        description="Número de unidades entregues no período. NULL se não informado.",
    )

    # === FINANCEIRO ===
    receita_liquida_milhoes: Optional[float] = Field(
        None,
        description="Receita líquida em R$ milhões. NULL se não informado.",
    )
    margem_bruta_percentual: Optional[float] = Field(
        None,
        description="Margem bruta em %. NULL se não informado.",
    )
    divida_liquida_milhoes: Optional[float] = Field(
        None,
        description=(
            "Dívida líquida em R$ milhões "
            "(positivo = dívida, negativo = caixa líquido). NULL se não informado."
        ),
    )

    # === LINHAGEM — preenchida pelo pipeline, nunca pelo LLM ===
    fonte_url: Optional[str] = Field(None, description="URL do PDF fonte")
    fonte_hash_sha256: Optional[str] = Field(None, description="SHA-256 do PDF fonte")
    data_processamento: Optional[datetime] = Field(None, description="Timestamp UTC do processamento")
    nome_arquivo: Optional[str] = Field(None, description="Nome do arquivo PDF")
