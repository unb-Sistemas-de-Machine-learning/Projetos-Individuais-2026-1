# ADR-0003: Estratégia híbrida de chunking (full-scan vs. semântico)

**Data:** 2026-06-05  
**Status:** aceito  
**Decisora:** Maria Eduarda Denis

## Contexto

Os PDFs de incorporadoras têm dois layouts predominantes com necessidades opostas:

1. **Boletins trimestrais clássicos** (≤ 8 páginas, alta densidade textual): enviar
   o documento inteiro preserva referências cruzadas entre tabelas em páginas
   diferentes (ex: nota de rodapé na última página explica coluna na primeira).

2. **Apresentações de investidores** (> 8 páginas, baixa densidade por slide):
   enviar tudo desperdiça tokens com páginas de gráfico sem texto extraível, e
   pode ultrapassar o limite de contexto do modelo.

## Decisão

Duas estratégias automáticas, escolhidas em `pdf_parser.escolher_estrategia`:

- **FULL_SCAN** (≤ `LIMIAR_PAGINAS_FULL_SCAN` = 8 páginas): concatena todas as
  páginas num único chunk.
- **CHUNKING_SEMÂNTICO** (> 8 páginas): descarta páginas com menos de
  `LIMIAR_DENSIDADE_BAIXA` = 200 caracteres e as sinaliza para fallback de imagem
  (ver ADR-0004).

A escolha é automática, baseada só no número de páginas — sem configuração por empresa.

## Consequências

**Positivas:**
- Nenhuma configuração manual por incorporadora nova; o pipeline se adapta ao layout.
- Páginas de gráfico (baixa densidade) são sinalizadas para fallback multimodal em
  vez de enviadas como texto vazio ao LLM.

**Negativas:**
- O limiar de 8 páginas é uma heurística — um boletim de 10 páginas seria chunked
  desnecessariamente. Ajustável via `LIMIAR_PAGINAS_FULL_SCAN`.

## Como validar esta decisão

`pytest tests/test_pdf_parser.py` — todos os 4 testes cobrem os dois layouts e o
comportamento de fallback.

**Resultado da validação:** 4/4 testes passam em 2026-06-30.
