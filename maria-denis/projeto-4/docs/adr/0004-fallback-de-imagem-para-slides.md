# ADR-0004: Fallback multimodal para páginas de baixa densidade textual

**Data:** 2026-06-05  
**Status:** aceito (implementação do fallback pendente na Fase 2)  
**Decisora:** Maria Eduarda Denis

## Contexto

Apresentações de investidores frequentemente contêm dados operacionais embutidos em
gráficos ou tabelas renderizadas como imagem. O texto extraível por PyMuPDF nessas
páginas é insuficiente (< 200 chars) — enviar ao LLM como texto puro resulta em
`confianca_extracao = BAIXA` ou campos `None` incorretamente.

## Decisão

Páginas com densidade textual baixa (`paginas_para_fallback_imagem` em
`pdf_parser.py`) são sinalizadas para renderização como imagem e envio ao LLM em
modo multimodal (vision). A função `llm_extractor.extrair_metricas` recebe a lista
de páginas-candidatas ao fallback para tratamento no próximo ciclo.

**Implementação atual:** a sinalização (`paginas_para_fallback_imagem`) está
implementada e testada. O envio multimodal real (renderizar página como PNG +
incluir no payload `messages`) está pendente de validação com PDF real (Fase 2).

## Consequências

**Positivas:**
- Dados de gráficos em slides não são perdidos silenciosamente.
- A flag `paginas_para_fallback_imagem` permite ao pipeline saber quais páginas
  precisam de tratamento especial sem reabrir o PDF.

**Negativas:**
- Custo adicional de tokens por imagem (modelos vision são mais caros por token).
- Renderização via PyMuPDF (`page.get_pixmap()`) adiciona latência.

## Como validar esta decisão

Rodar o pipeline com uma apresentação real em slide e conferir que campos de gráfico
chegam com `confianca_extracao = MEDIA` (via imagem) em vez de `None` (via texto vazio).

**Resultado da validação:** pendente — requer PDF real de apresentação de investidores.
Ver `docs/notas-de-validacao.md`.
