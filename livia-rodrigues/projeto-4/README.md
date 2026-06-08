# Projeto 4 — Pipeline de UDA (Unstructured Data Analysis) do Setor Habitacional

> **Aluna:** Livia Rodrigues
> **Matrícula:** `<preencher>`
> **Disciplina:** Sistemas de Machine Learning — 2026/1
> **Domínio:** Consolidação automatizada de prévias operacionais de incorporadoras (RI) para o *Boletim de Conjuntura do Setor Habitacional*

---

## 1. O que é

Pipeline de **Engenharia e Análise de Dados Não Estruturados (UDA)** que coleta prévias
operacionais em PDF nas Centrais de Resultados (RI) das incorporadoras, extrai os **valores
absolutos** das métricas de lançamentos e vendas usando um **LLM com contrato semântico**
(Pydantic), registra **linhagem** de cada dado até o PDF de origem e serve tudo por uma **API
REST** filtrável por empresa e período.

O diferencial exigido pelo desafio é a **resiliência a variações de layout**: o motor não
depende de coordenadas fixas nem regex frágil — quem entende o documento é o LLM, blindado por
um contrato semântico estrito. O mesmo código roda tanto no formato em **tabela** do Boletim 3T25
quanto no formato em **apresentação de slides** de uma Prévia Operacional.

## 2. Arquitetura (3 camadas obrigatórias)

```
                ┌──────────────────────────────────────────────────────────┐
                │  A. INGESTÃO ORIENTADA A EVENTOS                          │
   RI sites ───▶│  watcher (polling/cron) → descobre PDFs novos             │
                │  hash SHA-256 → idempotência (consulta o Catálogo)        │
                └───────────────┬──────────────────────────────────────────┘
                                │ (só PDFs inéditos seguem)
                ┌───────────────▼──────────────────────────────────────────┐
                │  B. PROCESSAMENTO (UDA)                                    │
                │  parsing (PyMuPDF) → chunking semântico → LLM (Claude)    │
                │  Contrato Semântico (Pydantic) blinda a saída              │
                └───────────────┬──────────────────────────────────────────┘
                                │ (registros validados + linhagem)
                ┌───────────────▼──────────────────────────────────────────┐
                │  C. SERVIÇO                                                │
                │  Catálogo de Dados (SQLite) + API REST (FastAPI)          │
                │  GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3     │
                └──────────────────────────────────────────────────────────┘
```

| Camada | Responsabilidade | Módulo |
|--------|------------------|--------|
| **Extração de Dados** | Parsing do PDF + chunking + extração via LLM | `src/uda/parsing.py`, `src/uda/extractor.py`, `src/uda/llm.py` |
| **Contrato Semântico** | Regras de negócio e validação passadas à IA; força tipos certos e NULL para ausentes | `src/uda/contracts.py` |
| **Catálogo e Linhagem** | Idempotência por hash + linhagem de cada linha até o PDF de origem | `src/uda/catalog.py` |

## 3. Estrutura de pastas

```
projeto-4/
├── README.md                  ← este arquivo
├── requirements.txt
├── config/sources.yaml        ← fontes de RI a observar
├── src/
│   ├── uda/                    ← núcleo do pipeline (camadas A e B)
│   │   ├── contracts.py        ← Contrato Semântico (Pydantic)
│   │   ├── catalog.py          ← Catálogo + linhagem + idempotência
│   │   ├── ingestion.py        ← gatilho de ingestão (polling)
│   │   ├── parsing.py          ← parsing de PDF + chunking semântico
│   │   ├── llm.py              ← motor LLM (Claude) + fallback offline
│   │   ├── extractor.py        ← orquestra parse → chunk → LLM → contrato
│   │   ├── pipeline.py         ← orquestrador ponta-a-ponta
│   │   └── config.py
│   ├── api/app.py              ← API REST (camada C)
│   └── cli.py                  ← entrypoint: run-once | watch | serve
├── tests/                      ← suíte pytest + fixtures de 2 layouts
├── solutions/                  ← solução A, B (adotada) e C comparadas
└── docs/                       ← mission-brief, ADRs, evidências, merge-readiness
```

## 4. Como executar

Veja o passo a passo completo em [`docs/workflow-runbook.md`](docs/workflow-runbook.md).
Resumo:

```bash
pip install -r requirements.txt

# 1) Roda uma vez sobre os PDFs/fontes configurados (modo offline por padrão)
python -m src.cli run-once

# 2) Observa as fontes continuamente (polling)
python -m src.cli watch --interval 86400

# 3) Sobe a API
python -m src.cli serve            # http://127.0.0.1:8000/docs
```

Para usar o LLM real (Claude), defina `ANTHROPIC_API_KEY` e `UDA_LLM_MODE=live`. Sem chave, o
pipeline roda em `UDA_LLM_MODE=offline` (extrator determinístico) para validar a arquitetura e
gerar evidências sem custo de API.

## 5. Mapa de entregáveis

- **Mission Brief:** [`docs/mission-brief.md`](docs/mission-brief.md)
- **Três soluções comparadas:** [`solutions/`](solutions/)
- **ADRs:** [`docs/adr/`](docs/adr/)
- **Evidências:** [`docs/evidence/`](docs/evidence/)
- **Merge-Readiness Pack:** [`docs/merge-readiness-pack.md`](docs/merge-readiness-pack.md)
- **Agent / Runbook / Relatório:** [`docs/agent.md`](docs/agent.md), [`docs/workflow-runbook.md`](docs/workflow-runbook.md), [`docs/relatorio-entrega.md`](docs/relatorio-entrega.md)
