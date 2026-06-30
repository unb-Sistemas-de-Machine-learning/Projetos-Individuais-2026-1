from pydantic import BaseModel, Field
from typing import List, Optional


class ConjunturaHabitacional(BaseModel):
    empresa: str = Field(description="Nome da construtora ou incorporadora.")
    ano: int = Field(description="Ano de referência do relatório.")
    trimestre: int = Field(description="Trimestre de referência do relatório (1, 2, 3 ou 4).")
    unidades_vendidas: Optional[int] = Field(None, description="Número absoluto de unidades vendidas no trimestre.")
    vgv_lancado: Optional[float] = Field(None, description="Valor Geral de Vendas (VGV) lançado em milhões de Reais (R$).")
    vgv_vendido: Optional[float] = Field(None, description="Valor Geral de Vendas (VGV) vendido em milhões de Reais (R$).")
    vso: Optional[float] = Field(None, description="Velocidade sobre a Oferta (VSO) consolidada em porcentagem.")
    estoque_unidades: Optional[int] = Field(None, description="Número bruto total de unidades em estoque.")
    receita_liquida: Optional[float] = Field(None, description="Receita líquida total registrada em milhões de Reais (R$).")


class ExtracaoResultado(BaseModel):
    registros: List[ConjunturaHabitacional] = Field(
        default_factory=list,
        description="Lista de registros de conjuntura encontrados no documento.",
    )


class RegistroConjuntura(ConjunturaHabitacional):
    source_url: str = Field(description="Link/origem do PDF de onde o dado foi extraído.")
    file_hash: str = Field(description="Hash SHA-256 do PDF de origem (idempotência + linhagem).")
    data_extracao: str = Field(description="Data/hora ISO em que o registro foi extraído.")
