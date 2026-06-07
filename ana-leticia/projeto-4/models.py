"""
models.py — Contrato Semântico (Semantic Contract)
Define o schema Pydantic que valida e blinda a saída do LLM.
Usa field validators para tratar valores ausentes, strings de erro e nulls.
"""

from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator
import re


class DadosOperacionais(BaseModel):
    """
    Contrato semântico central.
    Todos os campos monetários estão em R$ mil (MIL REAIS).
    Campos ausentes no documento original devem ser None (NULL no banco).
    NUNCA retornar percentuais de variação como valores absolutos.
    """

    empresa: str = Field(
        ...,
        description="Nome da construtora (ex: MRV, Cury, Tenda, Plano & Plano, Direcional, Pacaembu)",
    )
    ano: int = Field(..., ge=2020, le=2035, description="Ano do período (ex: 2025)")
    trimestre: str = Field(
        ...,
        pattern=r"^\dT\d{2}$",
        description="Trimestre no formato NTaa (ex: 3T25, 1T26)",
    )

    # ── Lançamentos ──────────────────────────────────────────────────────────
    lancamentos_valor: Optional[float] = Field(
        None,
        description=(
            "Valor ABSOLUTO de lançamentos em R$ mil. "
            "NÃO usar percentual de variação. Se ausente, retornar null."
        ),
    )
    lancamentos_unidades: Optional[int] = Field(
        None, description="Quantidade de unidades lançadas. Se ausente, retornar null."
    )

    # ── Vendas contratadas ────────────────────────────────────────────────────
    vendas_valor: Optional[float] = Field(
        None,
        description=(
            "Valor ABSOLUTO de vendas contratadas em R$ mil. "
            "NÃO usar percentual de variação. Se ausente, retornar null."
        ),
    )
    vendas_unidades: Optional[int] = Field(
        None, description="Quantidade de unidades vendidas. Se ausente, retornar null."
    )

    # ── VSO ───────────────────────────────────────────────────────────────────
    vso_percentual: Optional[float] = Field(
        None,
        ge=0,
        le=100,
        description="VSO (Velocidade de Vendas sobre Oferta) em %. Ex: 32.5. Se ausente, null.",
    )

    # ── Estoque ───────────────────────────────────────────────────────────────
    estoque_valor: Optional[float] = Field(
        None, description="Valor do estoque a valor de mercado em R$ mil. Se ausente, null."
    )
    estoque_unidades: Optional[int] = Field(
        None, description="Unidades em estoque. Se ausente, null."
    )

    # ── Landbank ──────────────────────────────────────────────────────────────
    landbank_valor: Optional[float] = Field(
        None,
        description=(
            "Valor potencial do banco de terrenos (landbank) em R$ mil. Se ausente, null."
        ),
    )

    # ── Segmento ──────────────────────────────────────────────────────────────
    segmento: Optional[str] = Field(
        None,
        description=(
            "Segmento de mercado predominante. Ex: 'MCMV', 'Alto Padrão', 'Médio Padrão', "
            "'Econômico', 'Multi-segmento'. Se não identificado, null."
        ),
    )

    # ── Notas de extração ─────────────────────────────────────────────────────
    extraction_notes: Optional[str] = Field(
        None,
        description=(
            "Observações sobre a extração: campos ausentes no documento, "
            "ambiguidades, unidades diferentes do padrão, etc."
        ),
    )

    # ── Validators ────────────────────────────────────────────────────────────

    @field_validator("empresa", mode="before")
    @classmethod
    def normalize_empresa(cls, v):
        if not v or not isinstance(v, str):
            raise ValueError("empresa não pode ser vazio")
        return v.strip().upper()

    @field_validator("trimestre", mode="before")
    @classmethod
    def normalize_trimestre(cls, v):
        if not v:
            raise ValueError("trimestre é obrigatório")
        v = str(v).strip().upper().replace(" ", "")
        # aceita formatos como '3T2025' → '3T25' ou '3T25' → '3T25'
        m = re.match(r"(\d)T(20)?(\d{2})", v)
        if m:
            return f"{m.group(1)}T{m.group(3)}"
        raise ValueError(f"Formato de trimestre inválido: {v}")

    @field_validator(
        "lancamentos_valor", "vendas_valor", "estoque_valor", "landbank_valor",
        mode="before",
    )
    @classmethod
    def coerce_monetary(cls, v):
        """Converte strings como '1.234.567' ou '1234567' para float. Rejeita percentuais."""
        if v is None or v == "" or v == "N/A" or v == "-":
            return None
        if isinstance(v, (int, float)):
            return float(v)
        s = str(v).strip()
        # Remove R$, espaços, mil, bi
        s = re.sub(r"[R$\s]", "", s)
        # Se vier com %, provavelmente é variação — recusa
        if "%" in s:
            return None
        # Normaliza separadores BR: '1.234,5' → 1234.5
        if re.search(r"\d\.\d{3},", s):
            s = s.replace(".", "").replace(",", ".")
        elif "," in s and "." not in s:
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
        try:
            return float(s)
        except ValueError:
            return None

    @field_validator("lancamentos_unidades", "vendas_unidades", "estoque_unidades", mode="before")
    @classmethod
    def coerce_int(cls, v):
        if v is None or v == "" or v == "N/A" or v == "-":
            return None
        if isinstance(v, int):
            return v
        s = str(v).strip().replace(".", "").replace(",", "")
        if "%" in s:
            return None
        try:
            return int(float(s))
        except ValueError:
            return None

    @model_validator(mode="after")
    def check_at_least_one_metric(self):
        """Pelo menos uma métrica principal deve estar presente."""
        metrics = [
            self.lancamentos_valor, self.lancamentos_unidades,
            self.vendas_valor, self.vendas_unidades,
        ]
        if all(m is None for m in metrics):
            raise ValueError(
                "Nenhuma métrica principal extraída. "
                "Verifique se o documento contém dados operacionais."
            )
        return self


class DocumentoMetadata(BaseModel):
    """Metadados do documento PDF coletado."""
    empresa: str
    ano: int
    trimestre: str
    tipo: str = Field(
        default="previa_operacional",
        description="Tipo do documento: 'previa_operacional' ou 'resultado_trimestral'",
    )
    url: str


class ExtractionResult(BaseModel):
    """Resultado completo de uma extração."""
    metadata: DocumentoMetadata
    dados: DadosOperacionais
    success: bool = True
    error: Optional[str] = None


# ── Prompt do sistema (System Prompt / Contrato de Extração) ──────────────────

SYSTEM_PROMPT = """
Você é um analista especialista em dados do setor de incorporação imobiliária brasileiro.
Sua tarefa é extrair métricas operacionais de relatórios e prévias operacionais de construtoras.

REGRAS ABSOLUTAS — NUNCA VIOLE:
1. Extraia SOMENTE valores ABSOLUTOS (R$ mil, unidades). JAMAIS retorne percentuais de variação
   (como -32%, +14%) como se fossem valores absolutos. Percentuais de variação devem ser ignorados.
2. Se um campo não existir no documento, retorne null. NUNCA invente ou estime valores.
3. Unidade monetária padrão: R$ mil (milhares de reais). Se o documento usar R$ milhões,
   multiplique por 1000 antes de retornar. Se usar R$ bilhões, multiplique por 1.000.000.
4. Responda APENAS com um objeto JSON válido, sem texto extra, sem markdown, sem blocos ```json.
5. O campo "trimestre" deve estar no formato NTaa (ex: "3T25", "1T26").
6. O campo "empresa" deve ser o nome exato da construtora (ex: "MRV", "CURY", "TENDA").
7. Se houver ambiguidade ou ausência, documente em "extraction_notes".

SCHEMA ESPERADO (todos os campos opcionais exceto empresa/ano/trimestre):
{
  "empresa": "string",
  "ano": integer,
  "trimestre": "NTaa",
  "lancamentos_valor": number_ou_null,
  "lancamentos_unidades": integer_ou_null,
  "vendas_valor": number_ou_null,
  "vendas_unidades": integer_ou_null,
  "vso_percentual": number_ou_null,
  "estoque_valor": number_ou_null,
  "estoque_unidades": integer_ou_null,
  "landbank_valor": number_ou_null,
  "segmento": "string_ou_null",
  "extraction_notes": "string_ou_null"
}
""".strip()
