"""
EXTRAÇÃO VIA CLAUDE API COM STRUCTURED OUTPUTS
================================================
Por que tool use em vez de JSON mode livre:

1. O "forced tool call" (tool_choice={"type": "tool", "name": ...}) garante
   que o LLM SEMPRE chame a ferramenta — nunca gera prosa fora do schema.
   Com JSON mode livre, o modelo pode emitir markdown ao redor do JSON ou
   quebrar o schema em casos extremos de documento confuso.

2. O schema da ferramenta é gerado diretamente do modelo Pydantic
   (model_json_schema()) — nenhuma duplicação manual entre schema.py e
   o payload da ferramenta.

3. As `description` dos campos Pydantic (schema.py) chegam ao LLM como
   instruções de extração, não só como metadados — é ali que fica o
   "nunca use variação percentual, use valor absoluto".
"""

from __future__ import annotations

import anthropic

from app.models.schema import ExtracaoLLMResponse

SYSTEM_PROMPT = (
    "Você é um analista especializado em incorporadoras de imóveis brasileiras. "
    "Sua tarefa é extrair métricas operacionais e financeiras de documentos de "
    "resultados trimestrais. "
    "Regras inegociáveis: (1) Use valores absolutos (R$ milhões / unidades), nunca "
    "variações percentuais YoY ou QoQ. (2) Se um campo não estiver claramente "
    "declarado no texto, retorne null — nunca invente nem extrapole. "
    "(3) Quando o documento comparar vários trimestres, registre uma entrada por "
    "combinação (empresa, ano, trimestre) nos 'metricas'."
)


def extrair_metricas(
    chunks: list[str],
    *,
    modelo: str | None = None,
    cliente: anthropic.Anthropic | None = None,
) -> ExtracaoLLMResponse:
    """Envia os chunks de texto ao Claude e retorna as métricas extraídas.

    Args:
        chunks: Partes do documento vindas de `pdf_parser.montar_chunks`.
        modelo: ID do modelo; usa `app.config.ANTHROPIC_MODEL` por padrão.
        cliente: Instância do cliente Anthropic; cria uma nova se omitido.
    """
    if modelo is None:
        from app import config
        modelo = config.ANTHROPIC_MODEL
    if cliente is None:
        from app import config
        cliente = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

    texto_completo = "\n\n---NOVA SEÇÃO---\n\n".join(chunks)

    resposta = cliente.messages.create(
        model=modelo,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[
            {
                "name": "registrar_metricas",
                "description": "Registra as métricas operacionais e financeiras extraídas do documento.",
                "input_schema": ExtracaoLLMResponse.model_json_schema(),
            }
        ],
        tool_choice={"type": "tool", "name": "registrar_metricas"},
        messages=[
            {
                "role": "user",
                "content": (
                    "Extraia todas as métricas operacionais e financeiras do "
                    f"documento abaixo:\n\n{texto_completo}"
                ),
            }
        ],
    )

    for bloco in resposta.content:
        if bloco.type == "tool_use" and bloco.name == "registrar_metricas":
            return ExtracaoLLMResponse(**bloco.input)

    raise RuntimeError(
        "O LLM não chamou a ferramenta 'registrar_metricas' — "
        "verifique se o modelo suporta tool use."
    )
