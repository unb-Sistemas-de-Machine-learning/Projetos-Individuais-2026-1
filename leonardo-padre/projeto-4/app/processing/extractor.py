"""
Extrator: usa Instructor + Groq para extrair MetricasOperacionais de chunks de texto.

Fluxo em dois passos para economizar tokens:
  1. triagem_rapida() — envia apenas os primeiros 500 chars ao LLM e verifica
     se o documento é uma Previa Operacional. Custo: ~200 tokens.
     Se nao for, o pipeline descarta e remove o arquivo sem processar o restante.
  2. extrair_metricas() — filtra chunks relevantes dentro do orcamento de
     MAX_CHARS_TOTAL e extrai o contrato completo.

Limite Groq free tier: ~12.000 TPM.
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
TRIAGEM_CHARS   = 500

CHUNK_KEYWORDS = [
    "lancamento", "lancamentos", "vgv", "vendas", "unidades",
    "estoque", "entrega", "entregas", "vso", "r$", "milhoes", "mil",
    "trimestre", "previa", "resultado", "operacional",
]

PROMPT_SISTEMA = """
Voce e um especialista em extracao de dados financeiros de incorporadoras imobiliarias brasileiras.

Sua tarefa e extrair metricas operacionais de trechos de Previa Operacional Trimestral.

## Regras obrigatorias

1. Extraia APENAS valores absolutos (ex: "R$ 1.200 milhoes"). Nunca percentuais de crescimento.
2. Ignore destaques de marketing, comparacoes YoY e projecoes futuras.
3. NAO infira nem estime nenhum numero. Se o valor nao constar explicitamente, retorne null.
4. Valores monetarios em R$ milhoes (BRL).
5. Se VSO aparecer como percentual (ex: "18%"), converta para decimal (0.18).
6. Registre o numero da pagina onde a tabela principal foi encontrada (pagina_origem).
7. Responda exclusivamente com o JSON do schema.
8. Nunca fabrique dados.
"""

_cliente: instructor.Instructor | None = None


def _obter_cliente() -> instructor.Instructor:
    global _cliente
    if _cliente is None:
        _cliente = instructor.from_openai(
            OpenAI(api_key=GROQ_API_KEY, base_url=OPENAI_BASE_URL)
        )
    return _cliente


# ── Triagem rapida ────────────────────────────────────────────────────────────

class _Triagem(BaseModel):
    e_previa_operacional: bool = Field(
        description=(
            "True se o documento for uma Previa Operacional Trimestral ou "
            "Release de Resultados de incorporadora imobiliaria brasileira. "
            "False para qualquer outro tipo de documento."
        )
    )
    motivo: str = Field(description="Explicacao breve (1 frase) da classificacao.")


def triagem_rapida(chunks: list[Chunk], empresa: str) -> bool:
    """
    Envia apenas os primeiros TRIAGEM_CHARS do documento ao LLM e verifica
    se ele e uma Previa Operacional ou Release de Resultados.

    Retorna True se deve ser processado, False se deve ser descartado.
    Em caso de falha na triagem, retorna True (melhor falso positivo que falso negativo).
    """
    if not chunks:
        return False

    amostra = chunks[0].text[:TRIAGEM_CHARS]

    try:
        resultado: _Triagem = _obter_cliente().chat.completions.create(
            model=OPENAI_MODEL,
            response_model=_Triagem,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Voce classifica documentos de incorporadoras imobiliarias brasileiras. "
                        "Responda apenas com o JSON solicitado."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Empresa: {empresa}\n\nInicio do documento:\n{amostra}",
                },
            ],
            max_retries=1,
        )
        logger.info(
            "[%s] Triagem: %s | %s",
            empresa,
            "relevante" if resultado.e_previa_operacional else "descartado",
            resultado.motivo,
        )
        return resultado.e_previa_operacional

    except Exception as exc:
        logger.warning("[%s] Triagem falhou (%s) — prosseguindo com extracao.", empresa, exc)
        return True


# ── Selecao de chunks ─────────────────────────────────────────────────────────

def _chunk_tem_dados(chunk: Chunk) -> bool:
    lower = chunk.text.lower()
    return any(kw in lower for kw in CHUNK_KEYWORDS)


def _selecionar_chunks(chunks: list[Chunk]) -> list[Chunk]:
    """Seleciona chunks relevantes dentro do orcamento de MAX_CHARS_TOTAL."""
    relevantes = sorted(
        [c for c in chunks if _chunk_tem_dados(c)],
        key=lambda c: c.page_number,
    )
    restantes = [c for c in chunks if not _chunk_tem_dados(c)]

    selecionados: list[Chunk] = []
    total = 0

    for chunk in relevantes + restantes:
        espaco = MAX_CHARS_TOTAL - total
        if espaco <= 0:
            break
        if len(chunk.text) <= espaco:
            selecionados.append(chunk)
            total += len(chunk.text)
        elif espaco > 200:
            selecionados.append(Chunk(page_number=chunk.page_number,
                                      text=chunk.text[:espaco]))
            total += espaco
            break

    logger.info(
        "Chunks: %d total, %d relevantes, %d enviados (%d chars / %d max)",
        len(chunks), len(relevantes), len(selecionados), total, MAX_CHARS_TOTAL,
    )
    return selecionados


# ── Extracao completa ─────────────────────────────────────────────────────────

def extrair_metricas(
    chunks: list[Chunk],
    empresa: str,
    source_pdf_url: str,
    source_pdf_hash: str,
) -> MetricasOperacionais | None:
    if not chunks:
        logger.warning("Nenhum chunk para extrair da empresa %s", empresa)
        return None

    chunks_enviados = _selecionar_chunks(chunks)
    if not chunks_enviados:
        logger.warning("Nenhum chunk relevante para %s", empresa)
        return None

    texto_documento = "\n\n---\n\n".join(
        f"[Pagina {c.page_number}]\n{c.text}" for c in chunks_enviados
    )
    prompt_usuario = (
        f"Empresa: {empresa}\n"
        f"URL do PDF: {source_pdf_url}\n"
        f"SHA-256: {source_pdf_hash}\n\n"
        f"Trechos do documento:\n\n{texto_documento}"
    )

    try:
        resultado: MetricasOperacionais = _obter_cliente().chat.completions.create(
            model=OPENAI_MODEL,
            response_model=MetricasOperacionais,
            messages=[
                {"role": "system", "content": PROMPT_SISTEMA},
                {"role": "user", "content": prompt_usuario},
            ],
            max_retries=2,
        )
        logger.info(
            "Extracao concluida — %s T%s/%s",
            resultado.empresa, resultado.trimestre, resultado.ano,
        )
        return resultado
    except Exception as exc:
        logger.error("Falha na extracao via LLM para %s: %s", empresa, exc)
        return None