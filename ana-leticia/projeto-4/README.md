# Projeto 4 — Pipeline UDA: Conjuntura do Setor Habitacional

Pipeline de Engenharia e Análise de Dados Inteligente para extração automatizada de prévias operacionais das incorporadoras brasileiras, alimentando o Relatório de Conjuntura do Ministério das Cidades.

---

## Arquitetura

```
┌─────────────────────────────────────────────────────────────┐
│                    CAMADA DE COLETA                         │
│  APScheduler (CronJob diário)  →  crawler.py               │
│  Polling das páginas de RI das construtoras                 │
│  Rate limiting educado (2s entre requisições)               │
└───────────────────────┬─────────────────────────────────────┘
                        │ URLs de PDFs descobertos
                        ▼
┌─────────────────────────────────────────────────────────────┐
│                GATILHO DE IDEMPOTÊNCIA                      │
│  SHA-256 do PDF  →  verificação no document_catalog         │
│  Se hash já existe: IGNORA (sem custo de API)               │
│  Se hash novo: segue para extração                          │
└───────────────────────┬─────────────────────────────────────┘
                        │ PDF bytes (apenas novos)
                        ▼
┌─────────────────────────────────────────────────────────────┐
│              CAMADA DE PROCESSAMENTO UDA                    │
│                                                             │
│  extractor.py                                               │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  PyMuPDF: parsing do PDF por página                 │   │
│  │  ↓                                                  │   │
│  │  Chunking Semântico: pontua relevância de cada      │   │
│  │  página com base em keywords operacionais           │   │
│  │  (top-N páginas com maior densidade de métricas)    │   │
│  │  ↓                                                  │   │
│  │  Claude API: extração com System Prompt blindado    │   │
│  │  (contrato semântico + regras anti-alucinação)      │   │
│  │  ↓                                                  │   │
│  │  Pydantic (DadosOperacionais): validação rígida     │   │
│  │  (rejeita percentuais, coerce unidades, null-safe)  │   │
│  └─────────────────────────────────────────────────────┘   │
└───────────────────────┬─────────────────────────────────────┘
                        │ DadosOperacionais validados
                        ▼
┌─────────────────────────────────────────────────────────────┐
│              CATÁLOGO E LINHAGEM (SQLite)                   │
│  document_catalog: hash, URL, empresa, período              │
│  operational_data: métricas + FK para document_catalog      │
│  Cada linha de dado rastreável até o PDF original           │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│                  CAMADA DE SERVIÇO (API)                    │
│  FastAPI — main.py                                          │
│  GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3T25    │
│  GET /api/catalogo (linhagem completa)                      │
│  POST /api/pipeline/trigger (disparo manual)                │
└─────────────────────────────────────────────────────────────┘
```

---

## Estrutura de arquivos

```
projeto-4/
├── main.py          # FastAPI — endpoints REST
├── scheduler.py     # APScheduler — polling diário + pipeline de ingestão
├── crawler.py       # Scraping das páginas de RI das construtoras
├── extractor.py     # Motor UDA: PyMuPDF + Chunking Semântico + Claude API
├── models.py        # Contrato Semântico Pydantic + System Prompt do LLM
├── database.py      # SQLite — catálogo, linhagem e persistência
├── requirements.txt
└── README.md
```

---

## Decisões de Arquitetura (ADRs)

### ADR-1: Estratégia de Ingestão — Polling vs Webhooks
**Decisão:** Polling diário com CronJob (APScheduler).  
**Justificativa:** Os portais de RI das construtoras brasileiras não oferecem webhooks ou feeds RSS padronizados. Polling diário às 07:00 UTC é suficiente (prévias são publicadas com frequência trimestral) e não sobrecarrega os servidores com requisições excessivas. O delay de 2 segundos entre fontes implementa rate limiting educado.

### ADR-2: Chunking Semântico vs Full-Scan
**Decisão:** Chunking Semântico por padrão, com fallback para Full-Scan em documentos ≤30 páginas.  
**Justificativa:** Prévias operacionais variam entre comunicados de 5 páginas e apresentações de 80+ slides. O Full-Scan em documentos longos seria caro (tokens) e lento. O chunking semântico pontua cada página por densidade de keywords operacionais (lançamentos, vendas, VSO, estoque, landbank) e envia apenas as top-N páginas relevantes ao LLM, reduzindo custo em até 70% em documentos extensos sem perda de recall.

### ADR-3: Modelo LLM — Claude Opus 4.5
**Decisão:** Claude Opus 4.5 via API Anthropic.  
**Justificativa:** Capacidade de raciocínio sobre documentos financeiros em português, seguindo instrução estruturada (JSON Schema). O sistema prompt blindado (SYSTEM_PROMPT em models.py) força extração de valores absolutos e tratamento de ausências como null, mitigando alucinações.

### ADR-4: Contrato Semântico — Pydantic v2
**Decisão:** Validação com Pydantic v2 + field validators customizados.  
**Justificativa:** O Pydantic atua como segunda linha de defesa após o LLM. Validators específicos rejeitam percentuais disfarçados de valores absolutos, normalizam separadores monetários BR (ponto como milhar, vírgula como decimal), e garantem que pelo menos uma métrica principal esteja presente antes de persistir.

### ADR-5: Banco de Dados — SQLite
**Decisão:** SQLite com linhagem em `document_catalog`.  
**Justificativa:** Volume de dados gerenciável (6 empresas × 4 trimestres × N anos). SQLite elimina dependência de infraestrutura externa, simplificando deploy. A tabela `document_catalog` garante rastreabilidade completa: cada linha de `operational_data` aponta para o PDF original via `document_id` e `source_pdf_url`.

---

## Como executar

### 1. Clonar e instalar dependências
```bash
pip install -r requirements.txt
```

### 2. Configurar variável de ambiente
```bash
export ANTHROPIC_API_KEY="sua-chave-aqui"
# Opcional: customizar horário do scheduler (padrão: diário às 07:00 UTC)
export PIPELINE_CRON="0 7 * * *"
```

### 3. Iniciar a API
```bash
python main.py
# ou
uvicorn main:app --reload --port 8000
```

### 4. Disparar pipeline manualmente (para testes)
```bash
curl -X POST http://localhost:8000/api/pipeline/trigger
```

### 5. Ingerir um PDF específico (backfill / teste)
```bash
curl -X POST "http://localhost:8000/api/pipeline/ingest-url" \
  -G \
  --data-urlencode "url=https://ri.mrv.com.br/previa-1t26.pdf" \
  --data-urlencode "empresa=MRV" \
  --data-urlencode "ano=2026" \
  --data-urlencode "trimestre=1T26"
```

---

## Endpoints da API

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| `GET` | `/api/conjuntura` | Dados operacionais (filtros: empresa, ano, trimestre) |
| `GET` | `/api/conjuntura/empresas` | Lista de empresas disponíveis |
| `GET` | `/api/conjuntura/periodos` | Períodos disponíveis |
| `GET` | `/api/catalogo` | Catálogo de documentos com linhagem |
| `GET` | `/api/pipeline/status` | Status do scheduler e últimos runs |
| `POST` | `/api/pipeline/trigger` | Disparo manual do pipeline |
| `POST` | `/api/pipeline/ingest-url` | Ingestão avulsa por URL |

### Exemplo de resposta — GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3T25

```json
[
  {
    "empresa": "MRV",
    "ano": 2025,
    "trimestre": "3T25",
    "lancamentos_valor": 2341000.0,
    "lancamentos_unidades": 8420,
    "vendas_valor": 1987000.0,
    "vendas_unidades": 7230,
    "vso_percentual": 32.5,
    "estoque_valor": 4120000.0,
    "estoque_unidades": 15300,
    "landbank_valor": 89000000.0,
    "segmento": "MCMV",
    "extraction_notes": null,
    "source_pdf_url": "https://ri.mrv.com.br/previa-3t25.pdf",
    "pdf_url": "https://ri.mrv.com.br/previa-3t25.pdf",
    "extracted_at": "2025-10-18T07:32:14",
    "processed_at": "2025-10-18T07:32:10"
  }
]
```

---

## Empresas monitoradas

| Empresa | Portal de RI |
|---------|-------------|
| MRV | ri.mrv.com.br |
| Cury | ri.construtorascury.com.br |
| Tenda | ri.tenenge.com.br |
| Direcional | ri.direcional.com.br |
| Plano & Plano | ri.planoplano.com.br |
| Pacaembu | ri.pacaembuconstrucoes.com.br |

---

## Contrato Semântico — Campos extraídos

| Campo | Tipo | Unidade | Descrição |
|-------|------|---------|-----------|
| `lancamentos_valor` | float | R$ mil | VGV de lançamentos |
| `lancamentos_unidades` | int | unidades | Qtd. de unidades lançadas |
| `vendas_valor` | float | R$ mil | VGV de vendas contratadas |
| `vendas_unidades` | int | unidades | Qtd. de unidades vendidas |
| `vso_percentual` | float | % | Velocidade de Vendas sobre Oferta |
| `estoque_valor` | float | R$ mil | Estoque a valor de mercado |
| `estoque_unidades` | int | unidades | Unidades em estoque |
| `landbank_valor` | float | R$ mil | Potencial do banco de terrenos |
| `segmento` | string | — | Segmento predominante |

> Todos os campos são nullable. Valores ausentes no documento original são persistidos como NULL.

---

## Diagrama de Linhagem (Data Lineage)

```
PDF (URL original)
    │
    ├─► document_catalog (hash SHA-256 + metadados + source_url)
    │       │ id
    │       ▼
    └─► operational_data (métricas + document_id + source_pdf_url)
```

Cada linha do banco pode ser auditada até o PDF original via:
```sql
SELECT od.*, dc.source_url, dc.file_hash
FROM operational_data od
JOIN document_catalog dc ON od.document_id = dc.id
WHERE od.empresa = 'MRV' AND od.trimestre = '3T25';
```
