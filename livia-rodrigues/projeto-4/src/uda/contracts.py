"""Contrato Semântico dos dados (camada obrigatória nº 2).

Este é o ponto central de revisão e validação do pipeline. O LLM é *obrigado*
a responder exatamente nestes tipos; qualquer desvio (string onde se espera
número, valor negativo de VGV, trimestre fora de 1..4) é rejeitado pela validação
do Pydantic antes de o dado tocar o banco — é o que "blinda o banco contra
alucinações e variações de layout".

Regras de negócio embutidas no contrato:
  * Só registramos VALORES ABSOLUTOS. As porcentagens de variação que o marketing
    de RI destaca ("+14% vs 2T25") são deliberadamente ignoradas — o histórico real
    é recalculado pelo banco a partir dos absolutos.
  * Todo campo métrico é opcional e o ausente vira `None` (NULL no banco). Nunca
    inventar zero nem estimar.
  * VGV é sempre normalizado para reais absolutos (ex.: "R$ 1,2 bilhão" -> 1200000000.0).
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

# Empresas no escopo do Boletim de Conjuntura 3T25 (usado para normalizar nomes).
EMPRESAS_CONHECIDAS = {
    "mrv": "MRV",
    "cury": "Cury",
    "tenda": "Tenda",
    "plano & plano": "Plano & Plano",
    "plano e plano": "Plano & Plano",
    "direcional": "Direcional",
    "pacaembu": "Pacaembu",
}


class MetricasOperacionais(BaseModel):
    """Métricas brutas (absolutas) de uma prévia operacional.

    Todos os valores de VGV em reais absolutos (R$). Unidades em quantidade
    inteira de imóveis. `None` significa "não informado no documento".
    """

    model_config = {"extra": "forbid"}  # rejeita campos alucinados fora do contrato

    # --- Lançamentos ---
    lancamentos_vgv_brl: Optional[float] = Field(
        None, description="VGV lançado no trimestre, em reais absolutos (100%% do projeto)."
    )
    lancamentos_unidades: Optional[int] = Field(
        None, description="Número de unidades lançadas no trimestre."
    )

    # --- Vendas ---
    vendas_liquidas_vgv_brl: Optional[float] = Field(
        None, description="Vendas líquidas (já descontados distratos), VGV em reais."
    )
    vendas_liquidas_unidades: Optional[int] = Field(
        None, description="Unidades líquidas vendidas no trimestre."
    )
    vendas_brutas_vgv_brl: Optional[float] = Field(
        None, description="Vendas brutas (antes de distratos), VGV em reais."
    )
    distratos_vgv_brl: Optional[float] = Field(
        None, description="Distratos no trimestre, VGV em reais."
    )

    # --- Indicadores derivados que as empresas reportam como absolutos ---
    vso_percent: Optional[float] = Field(
        None, description="VSO (Vendas Sobre Oferta) do trimestre, em pontos percentuais (0-100)."
    )
    landbank_vgv_brl: Optional[float] = Field(
        None, description="Banco de terrenos (landbank), VGV potencial em reais."
    )

    @field_validator(
        "lancamentos_vgv_brl",
        "vendas_liquidas_vgv_brl",
        "vendas_brutas_vgv_brl",
        "distratos_vgv_brl",
        "landbank_vgv_brl",
    )
    @classmethod
    def _vgv_nao_negativo(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and v < 0:
            raise ValueError("VGV não pode ser negativo (valor absoluto esperado).")
        return v

    @field_validator("lancamentos_unidades", "vendas_liquidas_unidades")
    @classmethod
    def _unidades_nao_negativas(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 0:
            raise ValueError("Número de unidades não pode ser negativo.")
        return v

    @field_validator("vso_percent")
    @classmethod
    def _vso_em_faixa(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not (0 <= v <= 100):
            raise ValueError("VSO deve estar entre 0 e 100.")
        return v


class ConjunturaRecord(BaseModel):
    """Registro consolidado de uma empresa em um trimestre — a unidade do banco.

    É exatamente o formato que o LLM deve devolver. A modelagem temporal
    (empresa, ano, trimestre) é a chave de negócio; `MetricasOperacionais`
    carrega os valores absolutos.
    """

    model_config = {"extra": "forbid"}

    empresa: str = Field(..., description="Nome da incorporadora (ex.: MRV, Cury, Tenda).")
    ano: int = Field(..., description="Ano de referência do trimestre, ex.: 2025.")
    trimestre: int = Field(..., description="Trimestre de referência: 1, 2, 3 ou 4.")
    metricas: MetricasOperacionais = Field(default_factory=MetricasOperacionais)

    # Auditabilidade: o LLM justifica e sinaliza incerteza/ausências.
    confianca: float = Field(
        1.0, ge=0.0, le=1.0, description="Confiança (0-1) na extração deste registro."
    )
    campos_ausentes: list[str] = Field(
        default_factory=list,
        description="Nomes dos campos não encontrados no documento (registrados como NULL).",
    )
    observacoes: Optional[str] = Field(
        None, description="Notas do extrator: ambiguidades, escala assumida, ressalvas."
    )

    @field_validator("trimestre")
    @classmethod
    def _trimestre_valido(cls, v: int) -> int:
        if v not in (1, 2, 3, 4):
            raise ValueError("Trimestre deve ser 1, 2, 3 ou 4.")
        return v

    @field_validator("ano")
    @classmethod
    def _ano_plausivel(cls, v: int) -> int:
        if not (2000 <= v <= 2100):
            raise ValueError("Ano fora de faixa plausível (2000-2100).")
        return v

    @field_validator("empresa")
    @classmethod
    def _normaliza_empresa(cls, v: str) -> str:
        return EMPRESAS_CONHECIDAS.get(v.strip().lower(), v.strip())

    @property
    def periodo(self) -> str:
        """Rótulo temporal canônico, ex.: '3T2025'."""
        return f"{self.trimestre}T{self.ano}"


class ExtractionEnvelope(BaseModel):
    """O que o LLM retorna por documento: um ou mais registros.

    Uma prévia individual traz uma empresa; um boletim consolidado traz várias.
    O envelope acomoda os dois casos sem mudar o contrato.
    """

    model_config = {"extra": "forbid"}

    registros: list[ConjunturaRecord] = Field(default_factory=list)


# Esquema JSON do contrato — passado ao LLM como "saída estruturada".
CONTRACT_JSON_SCHEMA = ExtractionEnvelope.model_json_schema()
