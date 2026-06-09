# SKILL 03 - Extracao LLM com Gemini API

> Como usar Gemini para extrair dados estruturados de PDFs de previas operacionais.

## Principio central

O pipeline nao depende de regex rigida para encontrar metricas. Ele envia chunks
semanticos do PDF para o Gemini, pede uma resposta JSON aderente ao contrato e
depois valida tudo com Pydantic.

Regras do extrator:

- Extrair apenas valores absolutos, nunca variacoes percentuais como `+32%`.
- Retornar `null` quando o campo nao existir no documento.
- Normalizar VGV para `R$ milhoes`.
- Normalizar unidades como inteiros.
- Responder apenas JSON.

## Configuracao

Use as variaveis no `.env`:

```bash
GEMINI_API_KEY=sua-chave-do-google-ai-studio
UDA_LLM_PROVIDER=gemini
UDA_LLM_MODEL=gemini-2.5-flash
UDA_LLM_FALLBACK_MODELS=gemini-2.5-flash-lite
UDA_LLM_MAX_TOKENS=2000
```

Para demonstracao offline:

```bash
UDA_LLM_PROVIDER=mock
```

O modo `mock` cria registros com confianca baixa e metricas nulas. Ele serve para
testar banco, API e fluxo sem chamar a API externa.

## Implementacao atual

O arquivo `processing/llm_extractor.py` contem:

- `EXTRACTION_SCHEMA`: schema JSON esperado do Gemini.
- `SYSTEM_PROMPT`: regras de extracao e normalizacao.
- `extract_from_chunk(...)`: envia um chunk ao Gemini e parseia JSON.
- `extract_from_document(...)`: processa todos os chunks e mescla resultados.
- `merge_extraction_results(...)`: prioriza campos nao nulos e maior confianca.
- `validate_extraction_sanity(...)`: alertas antes de salvar no banco.

## Contrato de saida

```json
{
  "empresa": "string ou null",
  "ano": 2025,
  "trimestre": 3,
  "lancamentos_unidades": 1234,
  "lancamentos_vgv_milhoes": 567.8,
  "vendas_unidades": 1200,
  "vendas_vgv_milhoes": 550.1,
  "vso_percentual": 18.5,
  "estoque_unidades": 31200,
  "confianca": "alta",
  "observacoes": "texto curto ou null"
}
```

## Teste com PDF local

```bash
python scripts/process_local_pdf.py ..\exemplo_Boletim_Conjuntura_2025_3T.pdf --empresa Consolidado --ano 2025 --trimestre 3 --force
```

Se aparecer erro de quota/limite do Gemini, confira a chave e o projeto no Google
AI Studio ou rode temporariamente com `UDA_LLM_PROVIDER=mock`.

## Rastreabilidade

Toda chamada ao LLM e registrada em `data/llm_calls.jsonl` com:

- empresa
- paginas do chunk
- provider/modelo
- estimativa de tokens
- preview da resposta
- status de sucesso/falha

Esses logs ajudam a justificar a origem dos dados extraidos e a auditar erros.

## Proximos passos

Depois da extracao:

- `SKILL_04_CONTRATO_SEMANTICO.md`: validar o JSON com Pydantic.
- `SKILL_05_CATALOGO_DADOS.md`: salvar no banco com linhagem.
