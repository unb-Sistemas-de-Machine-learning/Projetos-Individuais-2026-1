# Relatório de Entrega — Pipeline de UDA do Setor Habitacional

> **Aluna:** Livia Rodrigues · **Matrícula:** `<preencher>` · **Data:** 2026-06-08

## 1. Contexto e problema

80–90% dos dados são não estruturados. O Ministério das Cidades precisa consolidar
trimestralmente as prévias operacionais das incorporadoras (publicadas em PDF nas Centrais de
Resultados/RI) para o Boletim de Conjuntura. Os PDFs têm **layouts heterogêneos** e destacam
**porcentagens de variação** convenientes ao marketing. Este projeto entrega um pipeline de
**Análise de Dados Não Estruturados (UDA)** que transforma esses PDFs em um banco consultável de
**valores absolutos**, com linhagem e API.

## 2. Arquitetura (três camadas obrigatórias)

```
A. INGESTÃO (eventos)        B. PROCESSAMENTO (UDA)            C. SERVIÇO
RI → polling → hash/idemp. → parsing → chunking → LLM+contrato → catálogo+linhagem → API REST
```

- **A. Extração de dados:** `ingestion.py` (polling das Centrais, dedup por SHA-256) +
  `parsing.py` (PyMuPDF, sem coordenadas) + `extractor.py`/`llm.py` (LLM Claude ou offline).
- **B. Contrato semântico:** `contracts.py` (Pydantic) — só absolutos, ausente=NULL,
  validadores de negócio, `extra="forbid"`. O prompt do sistema blinda o banco.
- **C. Catálogo e linhagem:** `catalog.py` (SQLite) liga cada métrica ao PDF de origem; a API
  (`api/app.py`) serve `GET /api/conjuntura?empresa&ano&trimestre`.

## 3. Decisões-chave

| Decisão | Escolha | ADR |
| --- | --- | --- |
| Motor de extração | Pipeline nativo híbrido (B) | [001](adr/001-escolha-da-solucao.md) |
| Gatilho de ingestão | Polling/CronJob (+ RSS/Webhook como evolução) | [002](adr/002-gatilho-de-ingestao.md) |
| Segmentação | Híbrida adaptativa (full-scan / chunking semântico) | [003](adr/003-estrategia-de-chunking.md) |

## 4. Como a resiliência foi alcançada

- A leitura é **semântica** (LLM), não baseada em coordenadas/regex de layout.
- O matching de links e a detecção de período/empresa normalizam acento e separador.
- Validação no Pydantic rejeita qualquer saída fora do contrato.
- **Resultado verificado:** os layouts de **tabela** e de **slides** produzem **os mesmos valores
  absolutos** (evidência 02); o Boletim 3T25 (só %%) reconhece as empresas e marca métricas como
  **NULL** (evidência 05).

## 5. Extração de valores absolutos (anti-marketing)

O contrato e o prompt instruem o agente a **ignorar** as variações percentuais ("+14% vs 2T25") e
extrair apenas os brutos (VGV em reais, unidades), para o banco recalcular o histórico real. Há
teste dedicado garantindo que um "+18%" de slide nunca vira valor de métrica.

## 6. Modelagem temporal e API

Cada registro é único por `(empresa, ano, trimestre, documento)`. A API expõe:
`GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3`, `GET /api/empresas`,
`GET /api/documentos` (catálogo/linhagem), `GET /health`.

## 7. Validação

- **19 testes** automatizados passando (contrato, resiliência, idempotência, e2e).
- **Evidências reprodutíveis** em `docs/evidence/`, geradas por `scripts/gerar_evidencias.py`.

## 8. Como executar

Ver [workflow-runbook.md](workflow-runbook.md).

## 9. Trabalhos futuros

- Chunking por embeddings (RAG) para relatórios muito longos.
- Adoção de framework declarativo (Solução C) para escala.
- RSS/Webhook onde a empresa oferecer, reduzindo latência do gatilho.
- Migração do catálogo SQLite → Postgres (modelagem já compatível).
