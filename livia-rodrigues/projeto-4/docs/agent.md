# Agent Card — Extrator de Conjuntura Habitacional

> Cartão do agente de IA responsável pela camada de extração semântica do pipeline.

## Identidade

| Campo | Valor |
| --- | --- |
| **Nome** | Extrator UDA de Prévias Operacionais |
| **Função** | Converter texto de PDF de RI em registros estruturados de métricas absolutas |
| **Modelo (live)** | Claude (Anthropic), `claude-sonnet-4-6` por padrão (`UDA_LLM_MODEL`) |
| **Modo offline** | Extrator determinístico (sem API), para testes/CI e evidências |
| **Saída** | `ExtractionEnvelope` (Pydantic) — validada antes de tocar o banco |

## Contrato de comportamento (o que blinda o banco)

1. Extrai **apenas valores absolutos** (VGV em reais, unidades). Ignora porcentagens de variação.
2. Campo ausente → `null`. **Nunca** inventa, estima ou assume zero.
3. Normaliza VGV para reais (`R$ 1,2 bi` → `1200000000`).
4. Identifica `empresa`, `ano`, `trimestre`; boletim consolidado → um registro por empresa.
5. Responde **somente** JSON no schema do contrato.

O prompt do sistema que materializa essas regras está em `src/uda/llm.py` (`SYSTEM_PROMPT`).

## Entradas

- Texto extraído do PDF (full-scan ou chunk semântico, decidido em `parsing.py`).
- Dica opcional de empresa (`empresa_hint`) vinda da fonte de ingestão.

## Guardrails e validação

- **Pydantic** (`contracts.py`): tipos, faixas (VSO 0-100, trimestre 1-4), VGV não-negativo,
  `extra="forbid"` (barra campos alucinados).
- **Idempotência** (`catalog.py`): o agente nunca é chamado para um PDF já processado.
- **Auditabilidade**: cada registro carrega `confianca`, `campos_ausentes` e `observacoes`.

## Limitações

- A qualidade da extração em modo `live` depende do modelo e do texto fornecido.
- O modo `offline` reconhece um conjunto de rótulos comuns; layouts muito atípicos podem render
  mais `NULL` (comportamento conservador e seguro por design).

## Como invocar

```python
from src.uda.extractor import extract_from_pdf
outcome = extract_from_pdf(pdf_bytes, empresa_hint="MRV")
for registro in outcome.registros:
    ...  # ConjunturaRecord validado
```
