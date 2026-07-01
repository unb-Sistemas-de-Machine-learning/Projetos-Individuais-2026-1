import os
import json
import logging
from datetime import datetime, timezone

import google.generativeai as genai
from dotenv import load_dotenv
from pydantic import ValidationError

from app.pipeline.contracts import PreviewOperacional, ErroExtracao
from app.pipeline.pdf_parser import PaginaPDF

load_dotenv()

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Você é um extrator especializado de dados financeiros/operacionais do setor habitacional brasileiro.

REGRAS OBRIGATÓRIAS:
1. Extraia APENAS valores absolutos (R$ mil, número de unidades). NUNCA retorne percentuais de variação (ex: "+15%", "cresceu 20%") como valor principal.
2. Se um dado não estiver explicitamente no documento, retorne null. NUNCA invente ou estime valores.
3. Valores monetários devem estar em R$ mil:
   - Se o documento usar R$ (reais), divida por 1.000
   - Se o documento usar R$ milhões, multiplique por 1.000
   - Se o documento usar R$ bilhões, multiplique por 1.000.000
4. Ignore métricas de marketing e variações percentuais destacadas pelo RI. Foque nas tabelas de dados operacionais.
5. O campo "trimestre" deve ser extraído do período de referência do documento, não da data de publicação.
6. O campo "empresa" deve ser o nome oficial da construtora, não uma sigla inventada.
7. Retorne os dados estritamente no formato JSON especificado. Não adicione campos extras.
8. Para documentos com layout de slides/apresentação, analise as imagens das páginas para encontrar tabelas e gráficos com valores absolutos."""

JSON_SCHEMA = {
    "type": "object",
    "required": ["empresa", "ano", "trimestre"],
    "properties": {
        "empresa": {"type": "string"},
        "ano": {"type": "integer"},
        "trimestre": {"type": "string", "enum": ["1T", "2T", "3T", "4T"]},
        "vendas_contratadas": {"type": ["number", "null"]},
        "unidades_vendidas": {"type": ["integer", "null"]},
        "vso": {"type": ["number", "null"]},
        "lancamentos_valor": {"type": ["number", "null"]},
        "unidades_lancadas": {"type": ["integer", "null"]},
        "estoque_valor": {"type": ["number", "null"]},
        "unidades_estoque": {"type": ["integer", "null"]},
    },
}


def extrair_dados(
    paginas: list[PaginaPDF],
    fonte_url: str,
    hash_documento: str,
) -> PreviewOperacional | ErroExtracao:
    """Envia as páginas do PDF ao Gemini (texto + imagens) e retorna o contrato semântico validado."""
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

    modelo = genai.GenerativeModel(
        model_name=os.getenv("GEMINI_MODEL", "gemini-1.5-flash"),
        system_instruction=SYSTEM_PROMPT,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
            temperature=0,
        ),
    )

    instrucao = (
        f"Extraia os dados operacionais do relatório/prévia de construtora abaixo.\n\n"
        f"Retorne um JSON com exatamente este schema:\n{json.dumps(JSON_SCHEMA, ensure_ascii=False, indent=2)}\n\n"
        f"O documento tem {len(paginas)} página(s) com dados. "
        f"Analise tanto o texto quanto as imagens para encontrar os valores absolutos."
    )

    # Monta o conteúdo multimodal: instrução + pares (texto, imagem) por página
    partes = [instrucao]
    for p in paginas:
        if p.texto.strip():
            partes.append(f"\n[Página {p.numero} — texto extraído]\n{p.texto}")
        if p.imagem_png:
            partes.append({"mime_type": "image/png", "data": p.imagem_png})

    json_bruto = None
    try:
        response = modelo.generate_content(partes)
        json_bruto = response.text.strip()

        dados = json.loads(json_bruto)
        dados["fonte_url"] = fonte_url
        dados["hash_documento"] = hash_documento
        dados["data_coleta"] = datetime.now(timezone.utc).isoformat()

        resultado = PreviewOperacional(**dados)
        if resultado.dados_incompletos:
            logger.warning("Documento sem valores absolutos (só percentuais): %s", fonte_url)
        return resultado

    except (json.JSONDecodeError, KeyError) as e:
        logger.error("Resposta do Gemini não é JSON válido: %s", e)
        return ErroExtracao(motivo=f"JSON inválido: {e}", json_bruto=json_bruto)

    except ValidationError as e:
        logger.error("Contrato semântico rejeitou os dados: %s", e)
        return ErroExtracao(motivo=str(e), json_bruto=json_bruto)

    except Exception as e:
        logger.error("Erro na API do Gemini: %s", e)
        return ErroExtracao(motivo=f"Erro na API: {e}")
