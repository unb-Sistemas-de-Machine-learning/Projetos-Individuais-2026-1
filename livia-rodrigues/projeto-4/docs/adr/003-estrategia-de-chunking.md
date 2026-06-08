# ADR-003: Estratégia de segmentação (Chunking & Parsing)

> **Data:** 2026-06-08
> **Status:** aceita

## Contexto

Os documentos variam de comunicados curtos a relatórios extensos. Era preciso decidir como o PDF
é lido e enviado ao LLM, equilibrando **fidelidade ao contexto** (não cortar uma tabela ao meio)
contra **custo de tokens e latência**.

## Alternativas consideradas

### Full-Scan
Texto integral no prompt. Preserva todo o contexto, mas é caro/lento em documentos longos e pode
estourar a janela de contexto.

### Chunking semântico
Segmenta o documento em blocos e envia **só** os trechos com tabelas/métricas. Econômico em docs
longos, mas pode perder contexto se a segmentação for mal feita.

## Decisão

Adotada uma **estratégia híbrida adaptativa**, decidida por um limiar de caracteres
(`full_scan_char_threshold`, default 12.000):

- **Documento curto (≤ limiar):** `full_scan` — manda o texto inteiro. Prévias operacionais quase
  sempre caem aqui; o full-scan garante que nenhum rótulo/tabela seja cortado.
- **Documento longo (> limiar):** `semantic_chunk` — quebra em blocos (por linhas em branco como
  proxy de seção) e mantém só os que contêm sinais de métricas (`lançamentos`, `vendas`, `VGV`,
  `VSO`, `R$`, `unidades`...), reduzindo tokens antes de acionar o LLM.

O parsing usa **PyMuPDF** extraindo texto corrido, **sem coordenadas fixas** — robusto a tabela e
a slides.

## Consequências

**Positivas:** melhor relação custo/fidelidade; o caso comum (prévia curta) não paga overhead de
chunking, e o caso longo não estoura contexto nem custa caro.

**Custos/riscos:** a segmentação por blocos/keywords é heurística; documentos com layout muito
incomum podem exigir ajuste do limiar ou evoluir para chunking por embeddings (Solução C). O
campo `strategy` é registrado em cada extração para auditoria.

## Referências

- `src/uda/parsing.py` (`prepare_for_llm`, `RELEVANCE_KEYWORDS`)
- Evidência (`strategy`): `docs/evidence/01-run-once-offline.json`
