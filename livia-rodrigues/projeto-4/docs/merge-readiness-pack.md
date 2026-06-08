# Merge-Readiness Pack

> **Projeto:** Pipeline de UDA — Conjuntura do Setor Habitacional
> **Aluna:** Livia Rodrigues
> **Matrícula:** `<preencher>`
> **Data:** 2026-06-08

---

## 1. Resumo da solução escolhida

Pipeline nativo híbrido (Solução B) que coleta prévias operacionais/boletins em PDF nas Centrais
de Resultados (RI), extrai **valores absolutos** com LLM blindado por **Contrato Semântico**
(Pydantic), garante **idempotência por SHA-256**, registra **linhagem** até o PDF de origem e
serve tudo por **API REST** filtrável por empresa e período. Resiliente a layout (tabela e slides),
sem coordenadas fixas nem regex de layout.

## 2. Comparação entre as três alternativas

| Critério | Solution A | Solution B | Solution C |
| --- | --- | --- | --- |
| **Abordagem** | Full-Scan + LLM | Pipeline nativo híbrido | Framework declarativo (LOTUS/DocETL) |
| **Custo em docs longos** | Alto | **Médio** (chunking) | Baixo |
| **Resiliência a layout** | Alta (LLM) | **Alta (LLM)** | Alta |
| **Controle do contrato/NULL** | Alto | **Total** | Médio (caixa-preta) |
| **Auditabilidade** | Média | **Alta** (linhagem/confiança) | Média |
| **Complexidade de manutenção** | Baixa | Média | Alta (dependência) |
| **Adequação ao escopo** | Baseline | **Adotada** | Evolução p/ escala |

**Solução escolhida:** **B** — ver [ADR-001](adr/001-escolha-da-solucao.md).

## 3. Testes executados

19 testes automatizados (`python -m pytest`), todos passando — evidência em
[`evidence/07-pytest.txt`](evidence/07-pytest.txt).

| Teste | Descrição | Resultado |
| --- | --- | --- |
| `test_contract` | Validadores do contrato (VGV<0, VSO fora de faixa, trimestre inválido, campo alucinado, ausente→None) | Passou |
| `test_extraction_resilience` | Tabela e slides convergem nos mesmos absolutos; %% não viram métrica; Boletim→NULL | Passou |
| `test_catalog_idempotency` | SHA-256 não reprocessa; linhagem preserva `source_url`; filtros por período | Passou |
| `test_pipeline_api` | E2E ingestão→extração→catálogo→API REST | Passou |

## 4. Evidências de funcionamento

Em [`evidence/`](evidence/):

- [`01-run-once-offline.json`](evidence/01-run-once-offline.json) — ciclo completo (docs, registros, estratégia).
- [`02-resiliencia-dois-layouts.json`](evidence/02-resiliencia-dois-layouts.json) — **tabela e slides → mesmos absolutos**.
- [`03-idempotencia.txt`](evidence/03-idempotencia.txt) — 2ª passada não cria documento novo.
- [`04-catalogo-linhagem.json`](evidence/04-catalogo-linhagem.json) — catálogo com `source_url`/hash/status.
- [`05-boletim-percentual-vira-null.json`](evidence/05-boletim-percentual-vira-null.json) — Boletim 3T25 → métricas NULL.
- [`06-api-respostas.json`](evidence/06-api-respostas.json) — respostas da API.
- [`07-pytest.txt`](evidence/07-pytest.txt) — saída da suíte.

## 5. Cobertura dos critérios de avaliação

| Critério (especificação) | Onde é atendido |
| --- | --- |
| Qualidade do Contrato Semântico | `src/uda/contracts.py` + `SYSTEM_PROMPT` em `llm.py`; testes de contrato |
| Resiliência a variações de layout (≥ 2 layouts) | Evidência 02 (tabela vs. slides); `test_extraction_resilience` |
| Extração de valores absolutos (ignorar %%) | Regra no contrato/prompt; evidências 02 e 05 |
| Modelagem temporal e clareza da API | `records(empresa,ano,trimestre)`; `GET /api/conjuntura`; evidência 06 |
| Extração contínua orientada a eventos | `ingestion.py` (polling) + `pipeline.watch`; [ADR-002](adr/002-gatilho-de-ingestao.md) |
| Idempotência (evitar duplicidade) | SHA-256 + catálogo antes do LLM; evidência 03 |
| Catálogo e Linhagem | `catalog.py`; evidência 04 |

## 6. Limitações conhecidas

- Chunking semântico é heurístico (blocos/keywords), não embeddings — suficiente p/ o escopo.
- Modo `offline` reconhece rótulos comuns; layouts atípicos rendem mais NULL (conservador).
- URLs de RI em `config/sources.yaml` são exemplos; podem exigir ajuste de `pdf_match` por site.

## 7. Riscos

| Risco | Probabilidade | Impacto | Mitigação |
| --- | --- | --- | --- |
| LLM alucina valor | Média | Alto | Contrato Pydantic + prompt "ausente=NULL" + `extra=forbid` |
| Confundir % com absoluto | Alta | Alto | Regra explícita + teste dedicado |
| Mudança de layout/site | Alta | Médio | Extração semântica + matching robusto de links |

## 8. Decisões arquiteturais

- [ADR-001](adr/001-escolha-da-solucao.md) — escolha da Solução B
- [ADR-002](adr/002-gatilho-de-ingestao.md) — gatilho de ingestão (polling)
- [ADR-003](adr/003-estrategia-de-chunking.md) — estratégia de segmentação

## 9. Instruções de execução

Ver [workflow-runbook.md](workflow-runbook.md). Resumo: `pip install -r requirements.txt` →
`python -m src.cli run-once` → `python -m src.cli serve`.

## 10. Checklist de revisão

- [x] Mission brief preenchido
- [x] Três soluções comparadas (`solutions/`)
- [x] ADRs registrados (`docs/adr/`)
- [x] Contrato semântico implementado e testado
- [x] Idempotência por hash + catálogo com linhagem
- [x] Resiliência verificada em 2 layouts
- [x] API REST com filtros por empresa/período
- [x] Suíte de testes passando (19/19)
- [x] Evidências registradas (`docs/evidence/`)
- [x] Commits atômicos com racionalidade
- [x] Agent card e runbook preenchidos

## 11. Justificativa para merge

A entrega cobre as **três camadas obrigatórias** (extração, contrato semântico, catálogo+linhagem),
atende os **critérios de avaliação** (contrato robusto, resiliência a 2 layouts, valores absolutos,
modelagem temporal e API), tem **testes automatizados** e **evidências reprodutíveis**, e
documenta as decisões em ADRs. Pronta para revisão e merge via Pull Request.
