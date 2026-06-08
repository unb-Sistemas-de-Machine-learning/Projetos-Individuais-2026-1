# Solution B — Pipeline nativo híbrido **(ADOTADA)**

## Visão geral

Motor próprio em Python (PyMuPDF + LLM via SDK) com **segmentação adaptativa**: full-scan para
documentos curtos e **chunking semântico** para os longos. Em volta do motor, as três camadas
obrigatórias: **Contrato Semântico** (Pydantic) blindando a saída, **Catálogo + Linhagem** com
idempotência por hash, e **API REST** de serviço.

É a solução **implementada neste repositório**.

## Como funciona

1. **Ingestão** (`ingestion.py`): polling das Centrais de Resultados; SHA-256 + catálogo evitam
   reprocessar PDFs já vistos (idempotência antes do LLM).
2. **Parsing + segmentação** (`parsing.py`): texto via PyMuPDF; decide `full_scan` (curto) ou
   `semantic_chunk` (longo, mantendo só blocos com sinais de métricas) por limiar de caracteres.
3. **Extração** (`llm.py`): LLM (Claude) forçado ao schema do contrato; modo `offline`
   determinístico como fallback sem API.
4. **Contrato** (`contracts.py`): só valores absolutos, ausente=NULL, validadores de negócio.
5. **Catálogo** (`catalog.py`): grava registros e fecha a linhagem até a URL do PDF.
6. **API** (`api/app.py`): `GET /api/conjuntura?empresa&ano&trimestre`.

## Pontos fortes

- **Resiliente a layout**: quem entende o documento é o LLM; valida em tabela e em slides.
- **Econômica**: chunking corta tokens em docs longos; idempotência evita reprocessamento.
- **Auditável**: linhagem por linha, confiança e `campos_ausentes` registrados.
- **Controle total** do contrato e do tratamento de NULL — sem caixa-preta de framework.

## Limitações

- O chunking semântico é heurístico (por blocos/keywords); um RAG com embeddings seria mais
  sofisticado para documentos muito grandes (ver Solução C / trabalhos futuros).
- Mais código próprio para manter do que usar um framework pronto.

## Por que foi a adotada

Melhor relação **resiliência × custo × auditabilidade** para o escopo (prévias curtas +
boletins), atendendo diretamente os critérios de avaliação. Detalhes no
[ADR-001](../../docs/adr/001-escolha-da-solucao.md).

## Evidências

Todas as evidências em [`../../docs/evidence/`](../../docs/evidence/) — convergência de 2 layouts,
boletim→NULL, idempotência, catálogo+linhagem e respostas da API.
