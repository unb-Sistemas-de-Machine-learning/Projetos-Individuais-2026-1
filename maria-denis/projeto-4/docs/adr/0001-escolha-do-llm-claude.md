# ADR-0001: Uso da Claude API como motor de extração semântica

**Data:** 2026-06-01  
**Status:** aceito  
**Decisora:** Maria Eduarda Denis

## Contexto

O pipeline precisa extrair métricas operacionais e financeiras de PDFs heterogêneos
de incorporadoras brasileiras — boletins trimestrais estruturados em tabela, releases
de resultado e apresentações de investidores em formato slide. Modelos tradicionais de
extração (regex, pdfplumber + tablas, Camelot) falham quando o layout muda, que é o
caso frequente nesse setor.

## Decisão

Usar a Claude API (Anthropic) com *forced tool call* (structured outputs) como único
motor de extração semântica. O contrato de saída é definido pelo modelo Pydantic
`ExtracaoLLMResponse` em `app/models/schema.py`, cujo JSON schema é passado como
`input_schema` da ferramenta.

## Consequências

**Positivas:**
- Extração funciona independentemente do layout — o modelo "lê" o PDF como um humano.
- As `description` dos campos Pydantic chegam ao modelo como instruções de extração,
  eliminando engenharia de prompts por campo.
- Forced tool call garante que a saída sempre respeite o schema (sem JSON malformado).

**Negativas:**
- Custo por chamada (tokens de entrada + saída) — mitigado pelo check de hash antes
  de qualquer chamada ao LLM (documentos já processados nunca chegam à API).
- Latência da chamada de rede — aceitável para um pipeline assíncrono de polling.

## Como validar esta decisão

Executar `app.pipeline.processar_documento` manualmente com os dois PDFs de exemplo
(`data/pdfs/exemplos/`). Resultado esperado: todos os campos do contrato semântico
preenchidos ou `None` (nunca string vazia), `confianca_extracao` = ALTA para campos
de tabela direta, MEDIA/BAIXA para campos inferidos.

**Resultado da validação (Fase 2):** pendente — requer PDF real e chave de API ativa.
Ver `docs/notas-de-validacao.md`.
