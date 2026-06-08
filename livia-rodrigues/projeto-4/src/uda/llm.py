"""Motor de extração semântica (camada de extração via LLM).

Dois modos, selecionados por `UDA_LLM_MODE`:
  * "live": chama o LLM (Claude, por padrão) forçando a saída no Contrato Semântico.
    É o caminho resiliente a layout — quem entende o documento é o modelo.
  * "offline": extrator determinístico (sem custo de API), usado em testes/CI e para
    gerar evidências. Reconhece rótulos comuns de prévias operacionais e degrada com
    elegância (campos não encontrados viram NULL), respeitando o mesmo contrato.

Ambos retornam um `ExtractionEnvelope` validado pelo Pydantic — a validação do
contrato acontece igual nos dois caminhos.
"""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Optional

from .config import SETTINGS
from .contracts import (
    EMPRESAS_CONHECIDAS,
    ConjunturaRecord,
    ExtractionEnvelope,
    MetricasOperacionais,
)

# ---------------------------------------------------------------------------
# Prompt do sistema — o Contrato Semântico em linguagem natural.
# É aqui que "blindamos o banco": o LLM é instruído a só emitir valores absolutos,
# ignorar % de variação do marketing e marcar ausências como null.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """Você é um extrator de dados financeiros/operacionais de incorporadoras \
imobiliárias brasileiras. Sua única função é converter o texto de uma prévia operacional \
ou boletim em registros estruturados, seguindo RIGOROSAMENTE estas regras:

1. EXTRAIA APENAS VALORES ABSOLUTOS (VGV em reais, número de unidades). \
IGNORE completamente as porcentagens de variação destacadas (ex.: "+14% vs 2T25", \
"-32% a/a"). Essas variações são marketing de RI e NÃO devem virar dado.
2. Normalize VGV para reais absolutos: "R$ 1,2 bilhão" -> 1200000000, "R$ 980 milhões" -> 980000000.
3. Se uma métrica NÃO estiver explicitamente no texto, use null. NUNCA invente, estime \
ou deduza zero. Liste os campos ausentes em "campos_ausentes".
4. Identifique empresa, ano e trimestre. Um boletim consolidado pode conter VÁRIAS empresas \
-> gere um registro por empresa. Uma prévia individual gera um único registro.
5. Responda EXCLUSIVAMENTE com um objeto JSON no formato do schema fornecido, sem texto extra.
"""


def build_user_prompt(text: str, schema: dict, empresa_hint: Optional[str]) -> str:
    hint = f"\nDica: este documento parece ser da empresa '{empresa_hint}'.\n" if empresa_hint else ""
    return (
        f"Schema JSON da resposta (responda um objeto que valide nele):\n"
        f"{json.dumps(schema, ensure_ascii=False)}\n{hint}\n"
        f"Texto do documento:\n\"\"\"\n{text}\n\"\"\"\n"
    )


# ===========================================================================
# Modo LIVE — Claude (Anthropic)
# ===========================================================================
def _extract_live(text: str, empresa_hint: Optional[str]) -> ExtractionEnvelope:
    import anthropic  # import tardio: só necessário no modo live

    client = anthropic.Anthropic(api_key=SETTINGS.anthropic_api_key)
    schema = ExtractionEnvelope.model_json_schema()
    msg = client.messages.create(
        model=SETTINGS.llm_model,
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": build_user_prompt(text, schema, empresa_hint)}],
    )
    raw = "".join(block.text for block in msg.content if getattr(block, "type", "") == "text")
    payload = _coerce_json(raw)
    return ExtractionEnvelope.model_validate(payload)


def _coerce_json(raw: str) -> dict:
    """Extrai o objeto JSON da resposta do modelo, tolerando cercas de código."""
    raw = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if fence:
        raw = fence.group(1)
    else:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end != -1:
            raw = raw[start : end + 1]
    return json.loads(raw)


# ===========================================================================
# Modo OFFLINE — extrator determinístico (fallback sem API)
# ===========================================================================
def _deaccent_lower(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


_SCALE = {
    "bilho": 1e9, "bilhao": 1e9, "bilhoes": 1e9, "bi": 1e9, "bn": 1e9,
    "milho": 1e6, "milhao": 1e6, "milhoes": 1e6, "mi": 1e6, "mm": 1e6,
    "mil": 1e3,
}


def parse_br_number(s: str) -> Optional[float]:
    """Converte número em formato brasileiro ('1.234,5') ou simples para float."""
    s = s.strip()
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:        # 1.234,56 -> ponto milhar, vírgula decimal
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:                    # 1234,56 -> vírgula decimal
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):  # 1.234 / 12.000 -> milhar
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _find(block: str, synonyms: list[str], kind: str) -> Optional[float]:
    """Procura o valor de uma métrica logo após um de seus rótulos sinônimos."""
    btext = _deaccent_lower(block)
    for syn in synonyms:
        # tolera separadores/pontuação entre as palavras do rótulo
        label_re = r"[\s:\-\(\)/]*".join(re.escape(w) for w in syn.split())
        # o separador inicial absorve ')', ':', '=', '-' que aparecem após rótulos
        # como "Vendas Líquidas (VGV):" antes de chegar ao número.
        if kind == "money":
            num_re = r"[\s:=\)\(\-]*(?:r\$)?\s*([\d.,]+)\s*(bilhoes|bilhao|bilho|milhoes|milhao|milho|mil|bi|mi|bn|mm)?"
        elif kind == "percent":
            num_re = r"[\s:=\)\(\-]*([\d.,]+)\s*%?"
        else:  # units
            num_re = r"[\s:=\)\(\-]*([\d.,]+)"
        m = re.search(label_re + num_re, btext)
        if not m:
            continue
        value = parse_br_number(m.group(1))
        if value is None:
            continue
        if kind == "money":
            scale_word = (m.group(2) or "").strip()
            value *= _SCALE.get(scale_word, 1.0)
        if kind == "units":
            value = int(round(value))
        return value
    return None


def detect_period(text: str) -> Optional[tuple[int, int]]:
    """Detecta (ano, trimestre) em formatos comuns: '3T25', '3º trimestre de 2025'."""
    t = _deaccent_lower(text)
    m = re.search(r"(\d)\s*t\s*(\d{2,4})", t)             # 3T25 / 3T2025
    if m:
        tri = int(m.group(1))
        yr = int(m.group(2))
        yr = yr + 2000 if yr < 100 else yr
        if 1 <= tri <= 4:
            return yr, tri
    m = re.search(r"(\d)\s*[ºo]?\s*trimestre\s*(?:de\s*)?(\d{4})", t)  # 3º trimestre de 2025
    if m:
        tri, yr = int(m.group(1)), int(m.group(2))
        if 1 <= tri <= 4:
            return yr, tri
    return None


# Rótulos reconhecidos pelo extrator offline (cobre layouts de tabela e de slides).
_METRIC_LABELS = {
    "lancamentos_vgv_brl": ["vgv lancado", "lancamentos vgv", "vgv de lancamentos", "vgv lancamentos"],
    "lancamentos_unidades": ["unidades lancadas", "lancamentos unidades", "unidades lancamento"],
    "vendas_liquidas_vgv_brl": ["vendas liquidas vgv", "vgv vendas liquidas", "vendas liquidas", "vendas contratadas liquidas"],
    "vendas_liquidas_unidades": ["unidades vendidas", "vendas liquidas unidades", "unidades liquidas vendidas"],
    "vendas_brutas_vgv_brl": ["vendas brutas vgv", "vendas brutas"],
    "distratos_vgv_brl": ["distratos vgv", "distratos"],
    "vso_percent": ["vso"],
    "landbank_vgv_brl": ["landbank vgv", "landbank", "banco de terrenos"],
}
_KIND = {
    "lancamentos_vgv_brl": "money", "lancamentos_unidades": "units",
    "vendas_liquidas_vgv_brl": "money", "vendas_liquidas_unidades": "units",
    "vendas_brutas_vgv_brl": "money", "distratos_vgv_brl": "money",
    "vso_percent": "percent", "landbank_vgv_brl": "money",
}


def _company_blocks(text: str) -> list[tuple[str, str]]:
    """Segmenta o texto em (empresa, bloco) usando as empresas conhecidas como âncoras.

    Para uma prévia individual, normalmente há uma âncora só; para um boletim
    consolidado, várias. Se nenhuma âncora for achada, devolve um bloco único anônimo.
    """
    t = _deaccent_lower(text)
    hits = []
    for key, canon in EMPRESAS_CONHECIDAS.items():
        for m in re.finditer(re.escape(key), t):
            hits.append((m.start(), canon))
    if not hits:
        return [("", text)]
    hits.sort()
    blocks: list[tuple[str, str]] = []
    for i, (pos, canon) in enumerate(hits):
        end = hits[i + 1][0] if i + 1 < len(hits) else len(text)
        blocks.append((canon, text[pos:end]))
    return blocks


def _extract_offline(text: str, empresa_hint: Optional[str]) -> ExtractionEnvelope:
    period = detect_period(text)
    registros: list[ConjunturaRecord] = []
    for empresa, block in _company_blocks(text):
        empresa = empresa or (empresa_hint or "")
        if not empresa:
            continue
        values: dict = {}
        ausentes: list[str] = []
        for field_name, synonyms in _METRIC_LABELS.items():
            v = _find(block, synonyms, _KIND[field_name])
            if v is None:
                ausentes.append(field_name)
            else:
                values[field_name] = v
        # Sem período detectado e sem nenhuma métrica: não cria registro vazio.
        if period is None and not values:
            continue
        ano, tri = period or (0, 1)
        if ano == 0:
            continue
        registros.append(
            ConjunturaRecord(
                empresa=empresa,
                ano=ano,
                trimestre=tri,
                metricas=MetricasOperacionais(**values),
                confianca=0.6 if values else 0.2,  # offline é heurístico -> confiança menor
                campos_ausentes=ausentes,
                observacoes="Extração offline determinística (fallback sem LLM).",
            )
        )
    # Deduplica empresas repetidas mantendo o registro com mais métricas.
    by_company: dict[str, ConjunturaRecord] = {}
    for r in registros:
        prev = by_company.get(r.empresa)
        if prev is None or len(r.campos_ausentes) < len(prev.campos_ausentes):
            by_company[r.empresa] = r
    return ExtractionEnvelope(registros=list(by_company.values()))


# ===========================================================================
# Fachada
# ===========================================================================
def extract_records(text: str, empresa_hint: Optional[str] = None) -> ExtractionEnvelope:
    """Extrai registros do texto conforme o modo configurado (live/offline)."""
    if SETTINGS.llm_mode == "live":
        if not SETTINGS.anthropic_api_key:
            raise RuntimeError(
                "UDA_LLM_MODE=live requer ANTHROPIC_API_KEY. "
                "Defina a chave ou use UDA_LLM_MODE=offline."
            )
        return _extract_live(text, empresa_hint)
    return _extract_offline(text, empresa_hint)
