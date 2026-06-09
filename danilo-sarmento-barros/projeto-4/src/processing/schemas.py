from pydantic import BaseModel, Field, field_validator
from typing import Optional

class ExtracaoConjuntura(BaseModel):
    lancamentos_vgv: Optional[float] = Field(None, description="Valor Geral de Vendas (VGV) de lançamentos absolutos")
    vendas_liquidas: Optional[float] = Field(None, description="Vendas líquidas absolutas")
    distratos: Optional[float] = Field(None, description="Valor dos distratos (cancelamentos de vendas)")
    vendas_contratadas: Optional[float] = Field(None, description="Vendas contratadas totais")
    banco_terrenos: Optional[float] = Field(None, description="Valor potencial de vendas do banco de terrenos (Land Bank)")
    unidades_lancadas: Optional[int] = Field(None, description="Número absoluto de unidades lançadas")
    unidades_vendidas: Optional[int] = Field(None, description="Número absoluto de unidades vendidas")

    @field_validator("lancamentos_vgv", "vendas_liquidas", "distratos", "vendas_contratadas", "banco_terrenos")
    @classmethod
    def reject_negative(cls, v):
        if v is not None and v < 0:
            raise ValueError("Valores financeiros devem ser absolutos e positivos.")
        return v
