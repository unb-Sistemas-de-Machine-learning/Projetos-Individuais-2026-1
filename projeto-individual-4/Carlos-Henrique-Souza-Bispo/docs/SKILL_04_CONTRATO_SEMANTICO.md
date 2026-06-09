# SKILL 04 — Contrato Semântico (Pydantic v2)
> **Como definir e validar o modelo de dados que o LLM deve respeitar**

---

## Por Que o Contrato Semântico é o Alicerce do Pipeline

O Contrato Semântico é a **definição explícita do que você quer extrair**.
Sem ele, o LLM "inventa" campos, usa tipos errados ou omite dados críticos.

Com Pydantic v2, você tem:
- Tipagem forte (int, float, str, Optional)
- Validadores customizados por campo
- Serialização automática para JSON
- Mensagens de erro claras quando o LLM errar

> **Regra de ouro:** Implemente o Contrato Semântico ANTES de escrever qualquer
> código de scraping ou LLM. Ele é a especificação do seu banco de dados.

---

## Modelo de Dados Principal (`processing/validator.py`)

```python
# processing/validator.py

from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, Field, field_validator, model_validator
import logging

logger = logging.getLogger(__name__)


class DadosOperacionais(BaseModel):
    """
    Contrato Semântico: estrutura validada de dados operacionais
    extraídos de uma prévia trimestral de incorporadora.
    
    Todos os campos numéricos são Optional — o pipeline prefere
    null (dado ausente) a dado inventado pelo LLM.
    """
    
    # === IDENTIFICAÇÃO ===
    empresa: str = Field(
        description="Nome da incorporadora (ex: 'MRV', 'Cury', 'Tenda')"
    )
    ano: int = Field(
        ge=2020,    # greater or equal: mínimo 2020
        le=2030,    # less or equal: máximo 2030
        description="Ano de referência do trimestre"
    )
    trimestre: int = Field(
        ge=1, le=4,
        description="Trimestre de referência (1 a 4)"
    )
    
    # === LANÇAMENTOS ===
    lancamentos_unidades: Optional[int] = Field(
        default=None,
        ge=0,
        description="Unidades lançadas no trimestre (valor absoluto)"
    )
    lancamentos_vgv_milhoes: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="VGV de lançamentos em R$ milhões"
    )
    
    # === VENDAS ===
    vendas_unidades: Optional[int] = Field(
        default=None,
        ge=0,
        description="Unidades vendidas (contratadas) no trimestre"
    )
    vendas_vgv_milhoes: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="VGV de vendas contratadas em R$ milhões"
    )
    
    # === OUTRAS MÉTRICAS ===
    vso_percentual: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Velocidade de Vendas sobre Oferta (%)"
    )
    estoque_unidades: Optional[int] = Field(
        default=None,
        ge=0,
        description="Unidades em estoque ao final do trimestre"
    )
    
    # === QUALIDADE DA EXTRAÇÃO ===
    confianca: Literal["alta", "media", "baixa"] = Field(
        default="baixa",
        description="Autoavaliação do LLM sobre a qualidade da extração"
    )
    observacoes: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Alertas ou notas sobre a extração"
    )
    
    # === LINHAGEM (preenchido pelo pipeline, não pelo LLM) ===
    fonte_pdf_url: str = Field(
        description="URL do PDF original coletado no portal RI"
    )
    fonte_pdf_hash: str = Field(
        min_length=64,   # SHA-256 tem 64 chars hex
        max_length=64,
        description="SHA-256 do arquivo PDF (garante unicidade)"
    )
    data_extracao: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp UTC da extração"
    )
    
    # === VALIDADORES CUSTOMIZADOS ===
    
    @field_validator("empresa")
    @classmethod
    def normalize_company_name(cls, v: str) -> str:
        """Normaliza o nome da empresa para consistência no banco."""
        # Mapa de normalização para evitar variações
        normalize_map = {
            "mrv engenharia": "MRV",
            "mrv": "MRV",
            "cury construtora": "Cury",
            "cury": "Cury",
            "construtora tenda": "Tenda",
            "tenda": "Tenda",
            "plano e plano": "Plano&Plano",
            "plano & plano": "Plano&Plano",
            "plano&plano": "Plano&Plano",
            "direcional engenharia": "Direcional",
            "direcional": "Direcional",
            "pacaembu construtora": "Pacaembu",
            "pacaembu": "Pacaembu",
        }
        return normalize_map.get(v.lower().strip(), v.strip())
    
    @field_validator("lancamentos_vgv_milhoes", "vendas_vgv_milhoes")
    @classmethod
    def validate_vgv_range(cls, v: Optional[float]) -> Optional[float]:
        """VGV de grandes incorporadoras: entre R$10M e R$20B por trimestre."""
        if v is not None and v > 0 and (v < 1.0 or v > 20000.0):
            logger.warning(
                f"VGV fora do range esperado: R$ {v} M. "
                f"Verifique se a unidade está em milhões."
            )
        return v
    
    @model_validator(mode="after")
    def validate_internal_consistency(self) -> "DadosOperacionais":
        """Validações de consistência entre campos."""
        
        # Vendas não podem superar muito os lançamentos (em unidades)
        if (self.vendas_unidades and self.lancamentos_unidades and
                self.vendas_unidades > self.lancamentos_unidades * 3):
            logger.warning(
                f"[{self.empresa}] Vendas ({self.vendas_unidades}) muito "
                f"maiores que lançamentos ({self.lancamentos_unidades}). "
                f"Possível erro de extração."
            )
        
        return self
    
    class Config:
        # Permite criar o modelo com campos extras do LLM sem erro
        extra = "ignore"
        # Converte strings numéricas automaticamente ("1234" → 1234)
        coerce_numbers_to_str = False


def validate_llm_output(
    raw_data: dict,
    pdf_url: str,
    pdf_hash: str,
) -> Optional["DadosOperacionais"]:
    """
    Ponto de entrada para validação.
    Recebe o dict bruto do LLM e retorna o modelo validado (ou None se inválido).
    """
    try:
        # Injeta os campos de linhagem (o LLM não preenche esses)
        raw_data["fonte_pdf_url"] = pdf_url
        raw_data["fonte_pdf_hash"] = pdf_hash
        
        dados = DadosOperacionais(**raw_data)
        logger.info(
            f"Validação OK: {dados.empresa} {dados.trimestre}T{dados.ano}"
        )
        return dados
    
    except Exception as e:
        logger.error(f"Validação Pydantic falhou: {e}")
        logger.debug(f"Dados recebidos: {raw_data}")
        return None
```

---

## Serialização para o Banco de Dados

```python
# Como converter o modelo Pydantic para um dicionário salvo no SQLite

def to_db_dict(dados: DadosOperacionais) -> dict:
    """Converte o modelo para dict compatível com SQLAlchemy."""
    return {
        "empresa": dados.empresa,
        "ano": dados.ano,
        "trimestre": dados.trimestre,
        "lancamentos_unidades": dados.lancamentos_unidades,
        "lancamentos_vgv_milhoes": dados.lancamentos_vgv_milhoes,
        "vendas_unidades": dados.vendas_unidades,
        "vendas_vgv_milhoes": dados.vendas_vgv_milhoes,
        "vso_percentual": dados.vso_percentual,
        "estoque_unidades": dados.estoque_unidades,
        "confianca": dados.confianca,
        "observacoes": dados.observacoes,
        "fonte_pdf_url": dados.fonte_pdf_url,
        "fonte_pdf_hash": dados.fonte_pdf_hash,
        "data_extracao": dados.data_extracao.isoformat(),
    }
```

---

## Modelo de Resposta da API (diferente do modelo de extração!)

```python
# api/schemas.py — Schemas Pydantic para respostas da API REST

from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class EmpresaResponse(BaseModel):
    """Schema de resposta para dados de uma empresa em um trimestre."""
    empresa: str
    ano: int
    trimestre: str                      # "3T2025" (formatado para humanos)
    
    lancamentos_unidades: Optional[int]
    lancamentos_vgv_milhoes: Optional[float]
    vendas_unidades: Optional[int]
    vendas_vgv_milhoes: Optional[float]
    vso_percentual: Optional[float]
    estoque_unidades: Optional[int]
    
    # Metadados de linhagem (para auditoria)
    fonte_pdf_url: str
    data_extracao: datetime
    
    class Config:
        from_attributes = True   # Permite criar a partir de ORM objects


class ConjunturaResponse(BaseModel):
    """Schema de resposta para o endpoint principal /api/conjuntura."""
    total: int                          # Total de registros retornados
    filtros_aplicados: dict             # Quais filtros foram usados
    dados: list[EmpresaResponse]
    
    # Totais agregados (útil para o Boletim de Conjuntura)
    total_lancamentos_unidades: Optional[int]
    total_vendas_unidades: Optional[int]
    total_lancamentos_vgv_milhoes: Optional[float]
    total_vendas_vgv_milhoes: Optional[float]
```

---

## Exemplo de Dado Válido vs. Inválido

```python
# VÁLIDO — será aceito pelo Pydantic
dado_valido = {
    "empresa": "mrv",                    # Normalizado para "MRV"
    "ano": 2025,
    "trimestre": 3,
    "lancamentos_unidades": 7432,
    "lancamentos_vgv_milhoes": 2100.5,
    "vendas_unidades": 6891,
    "vendas_vgv_milhoes": 1950.2,
    "vso_percentual": 18.5,
    "estoque_unidades": 31200,
    "confianca": "alta",
    "observacoes": None,
}

# INVÁLIDO — será rejeitado (com mensagem clara)
dado_invalido_1 = {
    "empresa": "MRV",
    "ano": 2025,
    "trimestre": 5,                    # ❌ trimestre > 4
    "lancamentos_unidades": -100,      # ❌ negativo
    "vso_percentual": 150.0,           # ❌ maior que 100%
}

# INVÁLIDO — o LLM não deveria retornar isso, mas acontece:
dado_invalido_2 = {
    "empresa": "MRV",
    "ano": 2025,
    "trimestre": 3,
    "lancamentos_unidades": "Não informado",  # ❌ string, não int
    "lancamentos_vgv_milhoes": "R$ 2.100,5 milhões",  # ❌ string não normalizada
}
```

---

## Testando o Contrato Semântico

```python
# teste_contrato.py
from processing.validator import DadosOperacionais, validate_llm_output

# Simula saída do LLM
saida_llm = {
    "empresa": "cury",
    "ano": 2025,
    "trimestre": 3,
    "lancamentos_unidades": 1850,
    "lancamentos_vgv_milhoes": 520.3,
    "vendas_unidades": 2100,
    "vendas_vgv_milhoes": 590.1,
    "vso_percentual": 22.4,
    "estoque_unidades": None,  # Não informado no PDF — correto usar null
    "confianca": "alta",
    "observacoes": "Dados extraídos da tabela na página 3",
}

resultado = validate_llm_output(
    raw_data=saida_llm,
    pdf_url="https://ri.cury.com.br/docs/previa_3t25.pdf",
    pdf_hash="a" * 64,  # SHA-256 fictício para teste
)

if resultado:
    print(f"✅ Válido: {resultado.empresa} {resultado.trimestre}T{resultado.ano}")
    print(f"   Lançamentos: {resultado.lancamentos_unidades} un | R$ {resultado.lancamentos_vgv_milhoes}M")
    print(f"   Vendas: {resultado.vendas_unidades} un | R$ {resultado.vendas_vgv_milhoes}M")
else:
    print("❌ Dados inválidos — verifique os logs")
```

---

## Próximos Passos

Com o Contrato Semântico implementado, vá para:
- **SKILL_05_CATALOGO_DADOS.md** — salvar os dados validados no banco
- **SKILL_06_API_REST.md** — servir os dados via FastAPI
