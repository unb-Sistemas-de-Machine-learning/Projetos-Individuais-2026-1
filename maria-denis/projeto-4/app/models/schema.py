"""
CONTRATO SEMÂNTICO
===================
Este é o coração do desafio: o "contrato" que blinda o banco de dados
contra alucinações da IA e contra variações de layout entre as
incorporadoras (tabela, slide, texto corrido).

Regras de design aplicadas (e por quê):

1. Todo campo numérico de métrica operacional é Optional. Se a empresa
   não divulgou aquele dado naquele trimestre (ex: nem toda incorporadora
   reporta VSO), o LLM DEVE devolver None -> vira NULL no banco. Isso
   impede que o modelo "invente" um número para preencher uma lacuna.

2. Pedimos SEMPRE o valor absoluto (R$ milhões / unidades), nunca a
   variação percentual (%a.a, %T/T). É justamente essa variação que o
   RI das empresas costuma destacar visualmente para "maquiar" um
   resultado fraco — o contrato deliberadamente direciona o LLM a
   ignorar esse destaque de marketing e buscar o número cru.

3. `pagina_fonte` e `confianca_extracao` existem para permitir um
   "filtro de revisão": qualquer linha com confiança BAIXA pode ser
   sinalizada para revisão humana antes de entrar no relatório oficial,
   em vez de ser silenciosamente aceita como verdade.

4. As `Field(description=...)` não são apenas documentação: quando este
   modelo é usado com Structured Outputs / Strict Tool Use da Claude
   API, essas descrições são enviadas como parte do schema e orientam
   diretamente o comportamento do modelo durante a geração.
"""

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class TipoDocumento(str, Enum):
    PREVIA_OPERACIONAL = "previa_operacional"
    RELEASE_RESULTADOS = "release_resultados"
    APRESENTACAO_INVESTIDORES = "apresentacao_investidores"
    OUTRO = "outro"


class ConfiancaExtracao(str, Enum):
    ALTA = "alta"      # valor encontrado de forma explícita e inequívoca
    MEDIA = "media"    # valor inferido de contexto, ou parcialmente claro
    BAIXA = "baixa"    # valor ambíguo, conflitante ou não tabular


class MetricasTrimestrais(BaseModel):
    """
    Conjunto de métricas operacionais/financeiras de UMA incorporadora em
    UM trimestre, extraídas de UM documento de origem.
    """

    # --- Identificação (sempre obrigatória) ---
    empresa: str = Field(
        description="Nome da incorporadora exatamente como aparece no documento, "
        "normalizado para a razão social comercial mais conhecida (ex: 'MRV', "
        "'Direcional', 'Tenda', 'Cury', 'Plano & Plano')."
    )
    ticker: Optional[str] = Field(
        default=None, description="Código de negociação na B3, se mencionado (ex: MRVE3)."
    )
    ano: int = Field(description="Ano civil a que o trimestre se refere (ex: 2025).")
    trimestre: int = Field(
        description="Trimestre civil de 1 a 4 (1T, 2T, 3T, 4T). NUNCA o trimestre fiscal "
        "se for diferente do civil."
    )
    tipo_documento: TipoDocumento = Field(
        description="Classifique o documento de origem entre os tipos disponíveis."
    )
    data_publicacao: Optional[date] = Field(
        default=None, description="Data de publicação do documento, se identificável."
    )

    # --- Métricas operacionais (todas em VALOR ABSOLUTO, nunca variação %) ---
    lancamentos_rs_milhoes: Optional[float] = Field(
        default=None,
        description="Valor TOTAL de lançamentos no trimestre, convertido para R$ milhões. "
        "Use o valor absoluto bruto, NUNCA a variação percentual de lançamentos "
        "destacada no material (ex: ignore '+12% a.a.', extraia o R$ milhões).",
    )
    vendas_liquidas_rs_milhoes: Optional[float] = Field(
        default=None,
        description="Vendas líquidas contratadas no trimestre, em R$ milhões, valor absoluto.",
    )
    unidades_lancadas: Optional[int] = Field(
        default=None, description="Número absoluto de unidades lançadas no trimestre."
    )
    unidades_vendidas: Optional[int] = Field(
        default=None, description="Número absoluto de unidades vendidas no trimestre."
    )
    vso_percentual: Optional[float] = Field(
        default=None,
        description="VSO (Vendas sobre Oferta) do trimestre, em percentual (0-100). "
        "Este É um indicador reportado diretamente como %, diferente das variações "
        "YoY/QoQ que devem ser ignoradas.",
    )
    geracao_caixa_rs_milhoes: Optional[float] = Field(
        default=None,
        description="Geração (positivo) ou queima (negativo) de caixa no trimestre, "
        "em R$ milhões. Use sinal negativo para queima de caixa.",
    )
    divida_liquida_rs_milhoes: Optional[float] = Field(
        default=None, description="Dívida líquida ao final do trimestre, em R$ milhões."
    )
    margem_bruta_percentual: Optional[float] = Field(
        default=None, description="Margem bruta do trimestre, em percentual (0-100)."
    )
    lucro_liquido_rs_milhoes: Optional[float] = Field(
        default=None,
        description="Lucro (positivo) ou prejuízo (negativo) líquido do trimestre, em R$ milhões.",
    )

    # --- Metadados de auditoria / qualidade (parte do filtro de revisão) ---
    pagina_fonte: Optional[int] = Field(
        default=None,
        description="Número da página ou slide de onde a MAIORIA dos valores acima foi extraída.",
    )
    confianca_extracao: ConfiancaExtracao = Field(
        description="Sua confiança na correção destes dados. Use BAIXA sempre que houver "
        "ambiguidade, conflito entre seções do documento, ou dados não tabulares."
    )
    observacoes: Optional[str] = Field(
        default=None,
        description="Texto curto e literal (sem interpretação) sobre qualquer ressalva "
        "relevante: dado não encontrado, conflito entre páginas, métrica reportada em "
        "base diferente (%Co vs. consolidado), etc.",
    )

    @field_validator("trimestre")
    @classmethod
    def valida_trimestre(cls, v: int) -> int:
        if v not in (1, 2, 3, 4):
            raise ValueError("trimestre deve ser 1, 2, 3 ou 4")
        return v

    @field_validator("ano")
    @classmethod
    def valida_ano(cls, v: int) -> int:
        if not (2000 <= v <= 2100):
            raise ValueError("ano fora do intervalo plausível")
        return v

    @field_validator("vso_percentual", "margem_bruta_percentual")
    @classmethod
    def valida_percentual(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not (-100.0 <= v <= 100.0):
            raise ValueError("percentual fora do intervalo [-100, 100] — possível confusão "
                              "entre valor absoluto e variação percentual")
        return v


class ExtracaoLLMResponse(BaseModel):
    """
    Envelope retornado pelo LLM por chamada. Um único documento (ex: uma
    apresentação trimestral) pode conter dados de mais de uma empresa
    (raro) ou mais de um trimestre (comparativos históricos) — por isso
    a extração é uma LISTA de `MetricasTrimestrais`, nunca um objeto único.
    """

    documento_resumo: str = Field(
        description="Resumo de 1 frase do tipo/conteúdo do documento analisado."
    )
    metricas: list[MetricasTrimestrais] = Field(
        description="Uma entrada por combinação (empresa, ano, trimestre) encontrada no "
        "documento. Normalmente apenas uma, mas inclua mais se o documento trouxer "
        "comparativos de trimestres anteriores com dados completos."
    )