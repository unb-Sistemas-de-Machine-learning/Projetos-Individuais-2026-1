"""
Extrator: uma unica chamada LLM por documento.

Eliminada a chamada de triagem separada -- o schema unificado tem um campo
`relevante` que a LLM preenche primeiro. Se False, todos os outros campos
ficam null e o pipeline descarta sem processar.

Reducao de tokens:
  - Prompt compacto sem repeticao, usando tabela de rotulos alternativos.
  - MAX_CHARS_TOTAL = 8.000 chars (~2.000 tokens de contexto).
  - Uma unica chamada de API por documento.
"""
import logging

import instructor
from openai import OpenAI
from pydantic import BaseModel, Field

from app.config import GROQ_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL
from app.processing.chunker import Chunk
from app.schemas.operational import MetricasOperacionais

logger = logging.getLogger(__name__)

MAX_CHARS_TOTAL = 8_000

CHUNK_KEYWORDS = [
    "vgv", "lancamento", "lancamentos", "vendas", "unidades",
    "estoque", "entrega", "entregas", "vso", "r$", "milhoes", "mil",
    "trimestre", "previa", "resultado", "operacional",
    "lancamento", "lancamentos", "milhoes", "previa",
]

PROMPT_SISTEMA = """\
Extrator de dados operacionais de incorporadoras imobiliarias brasileiras.
Saida: SOMENTE o JSON do schema. Nenhum texto adicional.

PASSO 1 - TRIAGEM (execute primeiro):
Defina `relevante`:
  true  -> Previa Operacional, Release de Resultados ou Earnings Release
  false -> qualquer outro tipo (relatorio anual, fato relevante, ata, prospecto, ITR, DFP)
Se relevante=false: retorne null em todos os outros campos e pare.

PASSO 2 - EXTRACAO (so se relevante=true):

Periodo:
  ano       -> inteiro 4 digitos. "1T25" -> 2025
  trimestre -> 1T/Q1=1, 2T/Q2=2, 3T/Q3=3, 4T/Q4=4

Campos e rotulos aceitos:
  lancamentos_unidades -> "Lancamentos (un)", "Unidades Lancadas", "Units Launched"
  lancamentos_vgv_mi   -> "VGV Lancado", "VGV Lancamentos", "Lancamentos (R$ mi)"
  vendas_unidades      -> "Vendas Liquidas (un)", "Unidades Vendidas", "Units Sold", "Contratos Assinados"
  vendas_vgv_mi        -> "VGV Vendas Liquidas", "VGV Vendido", "Contracted Sales VGV"
  entregas_unidades    -> "Entregas (un)", "Unidades Entregues", "Units Delivered", "Chaves Entregues"
  estoque_unidades     -> "Estoque (un)", "Oferta Disponivel", "Inventory Units"
  estoque_vgv_mi       -> "VGV Estoque", "Estoque (R$ mi)", "Inventory VGV", "Oferta (R$ mi)"
  vso                  -> "VSO", "Velocidade de Vendas", "V/O", "Taxa de Absorcao", "Sales over Supply"

Conversao monetaria (resultado em R$ milhoes):
  "R$ 850 mi" | "R$ 850 MM" | "R$ 850 milhoes" -> 850.0
  "R$ 1,2 bi" | "R$ 1.200 mi"                  -> 1200.0
  "1.234.000 mil"                               -> 1234.0

VSO: sempre decimal. "18,5%" -> 0.185

REGRAS:
- Somente valores do trimestre corrente. Ignore acumulado anual (YTD, 9M, 6M).
- Ignore variacoes: "+15%", "vs trimestre anterior", crescimento.
- Prefira vendas liquidas sobre brutas se ambas presentes.
- Valor ausente ou incerto -> null. Nunca estime.
- Unidades -> inteiro. Monetario -> float em R$ mi. VSO -> float 0-1.
"""

_cliente: instructor.Instructor | None = None


def _obter_cliente() -> instructor.Instructor:
    global _cliente
    if _cliente is None:
        _cliente = instructor.from_openai(
            OpenAI(api_key=GROQ_API_KEY, base_url=OPENAI_BASE_URL)
        )
    return _cliente


class _Resultado(BaseModel):
    """Schema interno: triagem + extracao em uma chamada."""
    relevante: bool = Field(
        description="True se for Previa Operacional, Release ou Earnings Release. False caso contrario."
    )
    empresa: str | None = Field(default=None)
    ano: int | None = Field(default=None)
    trimestre: int | None = Field(default=None)
    lancamentos_unidades: int | None = Field(default=None)
    lancamentos_vgv_mi: float | None = Field(default=None)
    vendas_unidades: int | None = Field(default=None)
    vendas_vgv_mi: float | None = Field(default=None)
    entregas_unidades: int | None = Field(default=None)
    estoque_unidades: int | None = Field(default=None)
    estoque_vgv_mi: float | None = Field(default=None)
    vso: float | None = Field(default=None)
    pagina_origem: int | None = Field(default=None)


def _chunk_tem_dados(chunk: Chunk) -> bool:
    lower = chunk.text.lower()
    return any(kw in lower for kw in CHUNK_KEYWORDS)


def _selecionar_chunks(chunks: list[Chunk]) -> list[Chunk]:
    relevantes = sorted([c for c in chunks if _chunk_tem_dados(c)], key=lambda c: c.page_number)
    restantes  = [c for c in chunks if not _chunk_tem_dados(c)]
    selecionados: list[Chunk] = []
    total = 0
    for chunk in relevantes + restantes:
        espaco = MAX_CHARS_TOTAL - total
        if espaco <= 0:
            break
        if len(chunk.text) <= espaco:
            selecionados.append(chunk)
            total += len(chunk.text)
        elif espaco > 300:
            selecionados.append(Chunk(page_number=chunk.page_number, text=chunk.text[:espaco]))
            total += espaco
            break
    logger.info("Chunks: %d total, %d relevantes, %d enviados (%d chars)",
                len(chunks), len(relevantes), len(selecionados), total)
    return selecionados


def extrair_metricas(
    chunks: list[Chunk],
    empresa: str,
    source_pdf_url: str,
    source_pdf_hash: str,
) -> MetricasOperacionais | None:
    """
    Unica chamada LLM: decide relevancia e extrai metricas simultaneamente.
    Retorna None se irrelevante ou em caso de falha.
    """
    if not chunks:
        logger.warning("Nenhum chunk para %s", empresa)
        return None
    chunks_enviados = _selecionar_chunks(chunks)
    if not chunks_enviados:
        logger.warning("Nenhum chunk relevante para %s", empresa)
        return None
    texto = "\n\n---\n\n".join(f"[Pagina {c.page_number}]\n{c.text}" for c in chunks_enviados)
    prompt_usuario = f"Empresa: {empresa}\n\n{texto}"
    try:
        r: _Resultado = _obter_cliente().chat.completions.create(
            model=OPENAI_MODEL,
            response_model=_Resultado,
            messages=[
                {"role": "system", "content": PROMPT_SISTEMA},
                {"role": "user", "content": prompt_usuario},
            ],
            max_retries=2,
        )
    except Exception as exc:
        logger.error("Falha LLM para %s: %s", empresa, exc)
        return None
    if not r.relevante:
        logger.info("[%s] Documento irrelevante -- descartado.", empresa)
        return None
    if not r.empresa or r.ano is None or r.trimestre is None:
        logger.warning("[%s] Campos obrigatorios ausentes.", empresa)
        return None
    resultado = MetricasOperacionais(
        empresa=r.empresa,
        ano=r.ano,
        trimestre=r.trimestre,
        lancamentos_unidades=r.lancamentos_unidades,
        lancamentos_vgv_mi=r.lancamentos_vgv_mi,
        vendas_unidades=r.vendas_unidades,
        vendas_vgv_mi=r.vendas_vgv_mi,
        entregas_unidades=r.entregas_unidades,
        estoque_unidades=r.estoque_unidades,
        estoque_vgv_mi=r.estoque_vgv_mi,
        vso=r.vso,
        source_pdf_url=source_pdf_url,
        source_pdf_hash=source_pdf_hash,
        pagina_origem=r.pagina_origem,
    )
    logger.info("Extracao: %s T%s/%s | lanc=%s | vendas=%s | estoque=%s | vso=%s",
                resultado.empresa, resultado.trimestre, resultado.ano,
                resultado.lancamentos_vgv_mi, resultado.vendas_vgv_mi,
                resultado.estoque_vgv_mi, resultado.vso)
    return resultado


def triagem_rapida(chunks: list[Chunk], empresa: str) -> bool:
    """Obsoleto: triagem agora ocorre dentro de extrair_metricas."""
    return True