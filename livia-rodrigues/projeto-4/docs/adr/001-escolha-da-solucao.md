# ADR-001: Escolha da solução (motor de extração UDA)

> **Data:** 2026-06-08
> **Status:** aceita

## Contexto

O desafio exige um pipeline resiliente a variações de layout de PDFs de RI, com três camadas
obrigatórias (extração, contrato semântico, catálogo+linhagem) e uma API. Era preciso decidir
**como** construir o motor de extração, equilibrando resiliência, custo de tokens, controle
sobre o contrato e auditabilidade.

## Alternativas consideradas

### A — Full-Scan + LLM nativo
Texto inteiro do PDF no prompt de um LLM. Simples e fiel ao contexto, mas caro/lento em
documentos longos e sem filtragem de ruído.

### B — Pipeline nativo híbrido (adotada)
Motor próprio (PyMuPDF + LLM) com segmentação **adaptativa** (full-scan p/ curto, chunking
semântico p/ longo), Contrato Pydantic, idempotência por hash e catálogo com linhagem.

### C — Framework declarativo (LOTUS/DocETL)
Operadores semânticos prontos (`sem_extract`/`sem_filter`) e otimizações de escala, ao custo de
dependência pesada, curva de aprendizado e menos controle/auditabilidade.

## Decisão

Adotada a **Solução B**. Ela:

1. **Atende a resiliência** exigida — a leitura é semântica (LLM), não baseada em coordenadas/regex;
   validada em layout de tabela e de slides.
2. **Controla custo** — chunking corta tokens em docs longos e a idempotência por hash evita
   reprocessar PDFs já vistos antes de qualquer chamada de API.
3. **Maximiza auditabilidade** — contrato explícito, `campos_ausentes`, confiança e linhagem por
   linha; nada de caixa-preta.
4. **Incorpora a A** como o caminho `full_scan` para documentos curtos (não desperdiça a alternativa
   mais simples) e **deixa a C** como evolução natural para escala.

## Consequências

**Positivas:** controle total do contrato e do tratamento de NULL; fácil de testar (suíte com 19
testes); extensível para novas métricas/empresas.

**Custos/riscos:** mais código próprio para manter; chunking heurístico (não-embeddings) — mitigado
pelo limiar configurável e pela porta aberta à Solução C.

## Referências

- `src/uda/` (motor implementado), `solutions/`, `docs/merge-readiness-pack.md`
- [ADR-002](002-gatilho-de-ingestao.md), [ADR-003](003-estrategia-de-chunking.md)
