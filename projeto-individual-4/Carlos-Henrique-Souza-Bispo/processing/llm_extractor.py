from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from .chunker import DocumentChunk

logger = logging.getLogger(__name__)

try:
    from google import genai  # type: ignore
    from google.genai import types as genai_types  # type: ignore
except ImportError:  # pragma: no cover - depende do ambiente local
    genai = None
    genai_types = None

LLM_PROVIDER = os.getenv("UDA_LLM_PROVIDER", "gemini").lower()
LLM_MODEL = os.getenv("UDA_LLM_MODEL", "gemini-2.5-flash")
LLM_FALLBACK_MODELS = [
    model.strip()
    for model in os.getenv("UDA_LLM_FALLBACK_MODELS", "gemini-2.5-flash-lite").split(",")
    if model.strip()
]
MAX_TOKENS = int(os.getenv("UDA_LLM_MAX_TOKENS", "2000"))
PROMPT_VERSION = "v3.0-gemini"

EXTRACTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "empresa": {"type": ["string", "null"]},
        "ano": {"type": ["integer", "null"], "minimum": 2020, "maximum": 2030},
        "trimestre": {"type": ["integer", "null"], "minimum": 1, "maximum": 4},
        "lancamentos_unidades": {"type": ["integer", "null"], "minimum": 0},
        "lancamentos_vgv_milhoes": {"type": ["number", "null"], "minimum": 0},
        "vendas_unidades": {"type": ["integer", "null"], "minimum": 0},
        "vendas_vgv_milhoes": {"type": ["number", "null"], "minimum": 0},
        "vso_percentual": {"type": ["number", "null"], "minimum": 0, "maximum": 100},
        "estoque_unidades": {"type": ["integer", "null"], "minimum": 0},
        "confianca": {"type": "string", "enum": ["alta", "media", "baixa"]},
        "observacoes": {"type": ["string", "null"], "maxLength": 500},
    },
    "required": [
        "empresa",
        "ano",
        "trimestre",
        "lancamentos_unidades",
        "lancamentos_vgv_milhoes",
        "vendas_unidades",
        "vendas_vgv_milhoes",
        "vso_percentual",
        "estoque_unidades",
        "confianca",
        "observacoes",
    ],
}

SYSTEM_PROMPT = """Voce e um analista especializado em extrair dados operacionais
de previas trimestrais de incorporadoras imobiliarias brasileiras.

REGRAS ABSOLUTAS:
1. Extraia apenas valores absolutos. Ignore percentuais de variacao como +32% ou -19%.
2. Nunca invente dados. Se um campo nao esta no documento, retorne null.
3. Normalize VGV sempre para R$ milhoes:
   - R$ 2,1 bi -> 2100.0
   - R$ 2.100 MM -> 2100.0
   - R$ 1.234,5 milhoes -> 1234.5
4. Normalize unidades como inteiros: 1.432 unidades -> 1432.
5. Ignore chamadas de marketing e procure os dados brutos nas tabelas.
6. Responda somente no JSON aderente ao schema."""

SYSTEM_PROMPT_SLIDES = SYSTEM_PROMPT + """

ATENCAO: se o documento estiver em formato de slides, os dados podem aparecer
em bullets e cards, nao necessariamente em tabela. Ainda assim, extraia somente
valores absolutos."""

USER_PROMPT_TEMPLATE = """Extraia os dados operacionais do seguinte trecho de previa operacional.

EMPRESA REFERENCIA: {company_name}
TRIMESTRE ESPERADO: {expected_quarter}T{expected_year}

CONTEUDO DO DOCUMENTO:
{chunk_text}

Retorne apenas o JSON especificado."""


def _get_client():
    if genai is None:
        raise RuntimeError("google-genai nao esta instalado. Rode: pip install -r requirements.txt")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY nao configurada no ambiente ou .env")
    return genai.Client(api_key=api_key)


def _mock_extraction(company_name: str, expected_year: int, expected_quarter: int) -> dict:
    """Modo demonstrativo sem API externa. Nao use como extracao final."""
    return {
        "empresa": company_name,
        "ano": expected_year,
        "trimestre": expected_quarter,
        "lancamentos_unidades": None,
        "lancamentos_vgv_milhoes": None,
        "vendas_unidades": None,
        "vendas_vgv_milhoes": None,
        "vso_percentual": None,
        "estoque_unidades": None,
        "confianca": "baixa",
        "observacoes": "Modo mock/offline: registro criado sem chamada ao LLM. Ative GEMINI_API_KEY com cota para extracao real.",
    }


def _quota_message(exc: Exception) -> str:
    return (
        "Gemini retornou erro de quota/limite. A chave foi aceita, mas a conta/projeto "
        "pode estar sem credito, limite ou billing ativo. Verifique o Google AI Studio "
        "ou use UDA_LLM_PROVIDER=mock para demo local sem API."
    )


def _is_quota_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(marker in message for marker in ("429", "quota", "resource_exhausted", "rate limit"))


def _is_transient_llm_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(
        marker in message
        for marker in (
            "503",
            "unavailable",
            "high demand",
            "overloaded",
            "temporarily",
            "deadline",
            "timeout",
        )
    )


def _gemini_unavailable_message(exc: Exception) -> str:
    return (
        "Gemini retornou 503/alta demanda. O PDF foi baixado e salvo, mas a extracao "
        "LLM nao terminou. Tente processar novamente em alguns minutos ou use "
        "UDA_LLM_MODEL=gemini-2.5-flash-lite para priorizar throughput. "
        f"Detalhe: {str(exc)[:300]}"
    )


def _model_candidates() -> list[str]:
    candidates: list[str] = []
    for model in [LLM_MODEL, *LLM_FALLBACK_MODELS]:
        if model and model not in candidates:
            candidates.append(model)
    return candidates


def _extract_text_from_response(response: object) -> str:
    text = getattr(response, "text", None)
    if text:
        return str(text).strip()

    output_text = getattr(response, "output_text", None)
    if output_text:
        return str(output_text).strip()

    chunks: list[str] = []
    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            text = getattr(content, "text", None)
            if text:
                chunks.append(str(text))
    return "".join(chunks).strip()


def _strip_json_markdown(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    return text.strip()


def _apply_expected_defaults(data: dict, company_name: str, expected_year: int, expected_quarter: int) -> dict:
    payload = dict(data)
    if not payload.get("empresa"):
        payload["empresa"] = company_name
    if not payload.get("ano"):
        payload["ano"] = expected_year
    if not payload.get("trimestre"):
        payload["trimestre"] = expected_quarter
    if not payload.get("confianca"):
        payload["confianca"] = "baixa"
    return payload


def _gemini_config_variants() -> list[dict]:
    return [
        {
            "response_mime_type": "application/json",
            "response_json_schema": EXTRACTION_SCHEMA,
            "max_output_tokens": MAX_TOKENS,
        },
        {
            "response_mime_type": "application/json",
            "response_schema": EXTRACTION_SCHEMA,
            "max_output_tokens": MAX_TOKENS,
        },
        {
            "response_format": {
                "text": {
                    "mime_type": "application/json",
                    "schema": EXTRACTION_SCHEMA,
                }
            },
            "max_output_tokens": MAX_TOKENS,
        },
    ]


def _is_config_compatibility_error(exc: Exception) -> bool:
    message = str(exc).lower()
    config_terms = (
        "response_format",
        "responseformat",
        "response_json_schema",
        "responsejsonschema",
        "response_schema",
        "responseschema",
        "response_mime_type",
        "responsemimetype",
    )
    error_terms = ("unknown", "unexpected", "unrecognized", "extra inputs", "invalid field")
    return any(term in message for term in config_terms) and any(term in message for term in error_terms)


def _gemini_generate_json(client, system_prompt: str, user_message: str):
    prompt = f"{system_prompt}\n\n{user_message}"
    last_error: Exception | None = None
    for model in _model_candidates():
        for config in _gemini_config_variants():
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=config,
                )
                return response, model
            except Exception as exc:
                if _is_quota_error(exc):
                    raise
                if _is_transient_llm_error(exc):
                    last_error = exc
                    logger.warning("Modelo Gemini indisponivel (%s), tentando fallback se existir: %s", model, exc)
                    break
                if _is_config_compatibility_error(exc):
                    last_error = exc
                    logger.debug("Config Gemini incompativel, tentando formato alternativo: %s", exc)
                    continue
                raise

    if last_error is not None:
        if _is_transient_llm_error(last_error):
            raise RuntimeError(_gemini_unavailable_message(last_error)) from last_error
        raise last_error
    raise RuntimeError("Nao foi possivel montar configuracao Gemini")


def log_llm_call(
    company: str,
    chunk_pages: list[int],
    prompt: str,
    response: str,
    success: bool,
    model: str | None = None,
) -> None:
    log_path = Path(__file__).resolve().parents[1] / "data" / "llm_calls.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "company": company,
        "pages": chunk_pages,
        "success": success,
        "provider": LLM_PROVIDER,
        "model": model or LLM_MODEL,
        "prompt_tokens_estimate": len(prompt) // 4,
        "response_preview": response[:300],
    }
    with log_path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def extract_from_chunk(
    chunk: DocumentChunk,
    company_name: str,
    expected_year: int,
    expected_quarter: int,
    slides: bool = False,
) -> dict | None:
    user_message = USER_PROMPT_TEMPLATE.format(
        company_name=company_name,
        expected_quarter=expected_quarter,
        expected_year=expected_year,
        chunk_text=chunk.combined_text,
    )
    logger.info("Enviando chunk ao Gemini: paginas %s, ~%s tokens", chunk.source_pages, chunk.token_estimate)

    raw_text = ""
    try:
        if LLM_PROVIDER == "mock":
            data = _mock_extraction(company_name, expected_year, expected_quarter)
            log_llm_call(company_name, chunk.source_pages, user_message, json.dumps(data), success=True)
            return data
        if LLM_PROVIDER != "gemini":
            raise RuntimeError(f"UDA_LLM_PROVIDER invalido: {LLM_PROVIDER}. Use 'gemini' ou 'mock'.")

        client = _get_client()
        response, used_model = _gemini_generate_json(
            client,
            SYSTEM_PROMPT_SLIDES if slides else SYSTEM_PROMPT,
            user_message,
        )
        raw_text = _extract_text_from_response(response)
        if not raw_text:
            raise RuntimeError("Gemini retornou resposta vazia para o chunk selecionado")
        data = json.loads(_strip_json_markdown(raw_text))
        data = _apply_expected_defaults(data, company_name, expected_year, expected_quarter)
        log_llm_call(company_name, chunk.source_pages, user_message, raw_text, success=True, model=used_model)
        return data
    except json.JSONDecodeError:
        logger.exception("JSON invalido retornado pelo LLM")
        log_llm_call(company_name, chunk.source_pages, user_message, raw_text, success=False)
        return None
    except RuntimeError as exc:
        message = str(exc)
        logger.error(message)
        log_llm_call(company_name, chunk.source_pages, user_message, message, success=False)
        raise
    except Exception as exc:
        if _is_quota_error(exc):
            message = _quota_message(exc)
            logger.error(message)
            log_llm_call(company_name, chunk.source_pages, user_message, message, success=False)
            raise RuntimeError(message) from exc
        if _is_transient_llm_error(exc):
            message = _gemini_unavailable_message(exc)
            logger.error(message)
            log_llm_call(company_name, chunk.source_pages, user_message, message, success=False)
            raise RuntimeError(message) from exc
        logger.exception("Falha na extracao LLM")
        log_llm_call(company_name, chunk.source_pages, user_message, raw_text, success=False)
        return None


def merge_extraction_results(results: list[dict]) -> dict:
    confidence_order = {"alta": 0, "media": 1, "baixa": 2}
    sorted_results = sorted(results, key=lambda item: confidence_order.get(item.get("confianca", "baixa"), 99))
    merged = sorted_results[0].copy()
    fields = (
        "lancamentos_unidades",
        "lancamentos_vgv_milhoes",
        "vendas_unidades",
        "vendas_vgv_milhoes",
        "vso_percentual",
        "estoque_unidades",
    )
    for field in fields:
        if merged.get(field) is None:
            for result in sorted_results[1:]:
                if result.get(field) is not None:
                    merged[field] = result[field]
                    break
    notes = [item.get("observacoes") for item in sorted_results if item.get("observacoes")]
    merged["observacoes"] = "Dados mesclados de multiplos chunks. " + " | ".join(notes[:3])
    return merged


def extract_from_document(
    chunks: list[DocumentChunk],
    company_name: str,
    expected_year: int,
    expected_quarter: int,
) -> dict | None:
    if not chunks:
        logger.error("Nenhum chunk para processar")
        return None

    slides = company_name.strip().lower() == "mrv"
    results: list[dict] = []
    for chunk in chunks:
        result = extract_from_chunk(chunk, company_name, expected_year, expected_quarter, slides=slides)
        if result:
            results.append(result)

    if not results:
        return None
    if len(results) == 1:
        return results[0]
    return merge_extraction_results(results)


def validate_extraction_sanity(data: dict, company_name: str) -> list[str]:
    warnings: list[str] = []
    if (
        data.get("lancamentos_vgv_milhoes")
        and data.get("vendas_vgv_milhoes")
        and data["lancamentos_vgv_milhoes"] < data["vendas_vgv_milhoes"] * 0.3
    ):
        warnings.append("VGV de lancamentos muito menor que VGV de vendas")
    if data.get("vso_percentual") and data["vso_percentual"] > 80:
        warnings.append("VSO acima de 80%, revisar extracao")
    if data.get("lancamentos_unidades") and data["lancamentos_unidades"] < 10:
        warnings.append("Lancamentos com menos de 10 unidades, revisar escala")
    for warning in warnings:
        logger.warning("[%s] %s", company_name, warning)
    return warnings


def extract_from_image(
    image_path: str | Path,
    company_name: str,
    expected_year: int,
    expected_quarter: int,
) -> dict | None:
    path = Path(image_path)
    user_text = (
        f"Extraia os dados operacionais desta imagem. Empresa: {company_name}. "
        f"Periodo esperado: {expected_quarter}T{expected_year}. Retorne apenas JSON."
    )
    raw_text = ""
    try:
        if LLM_PROVIDER == "mock":
            return _mock_extraction(company_name, expected_year, expected_quarter)
        if LLM_PROVIDER != "gemini":
            raise RuntimeError(f"UDA_LLM_PROVIDER invalido: {LLM_PROVIDER}. Use 'gemini' ou 'mock'.")

        if genai_types is None or not hasattr(genai_types, "Part"):
            logger.warning("Extracao por imagem requer google-genai com suporte a Part.from_bytes")
            return None

        image_part = genai_types.Part.from_bytes(data=path.read_bytes(), mime_type="image/png")
        client = _get_client()
        response = client.models.generate_content(
            model=LLM_MODEL,
            contents=[f"{SYSTEM_PROMPT}\n\n{user_text}", image_part],
            config=_gemini_config_variants()[0],
        )
        raw_text = _extract_text_from_response(response)
        return _apply_expected_defaults(json.loads(_strip_json_markdown(raw_text)), company_name, expected_year, expected_quarter)
    except Exception:
        logger.exception("Falha na extracao LLM por imagem")
        return None
