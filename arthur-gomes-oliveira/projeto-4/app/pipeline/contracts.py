from pydantic import BaseModel, Field, model_validator
from typing import Optional
from enum import Enum


class Trimestre(str, Enum):
    T1 = "1T"
    T2 = "2T"
    T3 = "3T"
    T4 = "4T"


class PreviewOperacional(BaseModel):
    empresa: str = Field(description="Nome da construtora")
    ano: int = Field(description="Ano de referência do relatório")
    trimestre: Trimestre = Field(description="Trimestre de referência")

    # métricas de vendas (valores absolutos, nunca percentuais)
    vendas_contratadas: Optional[float] = Field(None, description="Vendas contratadas brutas em R$ mil. NULL se não encontrado.")
    unidades_vendidas: Optional[int] = Field(None, description="Número absoluto de unidades vendidas no período. NULL se não encontrado.")
    vso: Optional[float] = Field(None, description="Velocidade sobre oferta em percentual (0-100). NULL se não encontrado.")

    # métricas de lançamentos
    lancamentos_valor: Optional[float] = Field(None, description="Valor total de lançamentos em R$ mil. NULL se não encontrado.")
    unidades_lancadas: Optional[int] = Field(None, description="Número de unidades lançadas. NULL se não encontrado.")

    # métricas operacionais
    estoque_valor: Optional[float] = Field(None, description="Valor do estoque a valor de mercado em R$ mil. NULL se não encontrado.")
    unidades_estoque: Optional[int] = Field(None, description="Número de unidades em estoque. NULL se não encontrado.")

    # linhagem — preenchidos pelo pipeline, não pelo LLM
    fonte_url: str = Field(description="URL do PDF original")
    data_coleta: str = Field(description="Data/hora da coleta no formato ISO 8601")
    hash_documento: str = Field(description="SHA-256 do arquivo PDF")

    # flag informativa — não bloqueia a extração, mas permite identificar registros incompletos
    dados_incompletos: bool = Field(False, description="True quando todas as métricas são NULL (doc só tem percentuais).")

    @model_validator(mode="after")
    def validar_contrato(self) -> "PreviewOperacional":
        # campos obrigatórios já são validados pelo Pydantic (empresa, ano, trimestre)

        # marca como incompleto quando todas as métricas são NULL (ex: Boletim tem só %)
        metricas = [
            self.vendas_contratadas, self.unidades_vendidas,
            self.lancamentos_valor, self.unidades_lancadas,
            self.estoque_valor, self.unidades_estoque,
        ]
        if all(m is None for m in metricas):
            object.__setattr__(self, "dados_incompletos", True)

        # rejeita valores monetários negativos
        for campo, valor in [
            ("vendas_contratadas", self.vendas_contratadas),
            ("lancamentos_valor", self.lancamentos_valor),
            ("estoque_valor", self.estoque_valor),
        ]:
            if valor is not None and valor < 0:
                raise ValueError(f"Valor negativo inválido em '{campo}': {valor}")

        return self


class ErroExtracao(BaseModel):
    """Representa uma extração que falhou na validação do contrato semântico."""
    motivo: str
    json_bruto: Optional[str] = None
