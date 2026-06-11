from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class MetricaHabitacional(BaseModel):
    empresa: str = Field(..., description="Nome padronizado da construtora (MRV, Direcional, Cury, Tenda, etc.)")
    ano: int = Field(..., description="Ano de referência dos dados")
    trimestre: int = Field(..., description="Dígito do trimestre avaliado (1, 2, 3 ou 4)")
    
    unidades_vendidas: Optional[float] = Field(None, description="Variação percentual de unidades vendidas no trimestre em relação ao trimestre anterior (ex: -6 para -6%)")
    unidades_lancadas: Optional[float] = Field(None, description="Variação percentual de unidades lançadas no trimestre em relação ao trimestre anterior (ex: 27 para +27%)")
    receita_liquida: Optional[float] = Field(None, description="Receita líquida em R$ informada no período, se disponível")
    estoque_liquido: Optional[int] = Field(None, description="Estoque líquido de unidades ao fim do período, se disponível")
    m2_vendido: Optional[float] = Field(None, description="Metros quadrados (m²) vendidos no trimestre, se disponível")
    
    pdf_hash: str = Field(..., description="Assinatura única SHA-256 do arquivo PDF")
    pdf_url: str = Field(..., description="URL de origem do portal de RI")
    data_processamento: datetime = Field(default_factory=datetime.now, description="Data e hora da extração")