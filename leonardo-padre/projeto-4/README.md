# UDA Pipeline — Prévias Operacionais

Pipeline de **Análise de Dados Não-Estruturados** para extração automática de Prévias Operacionais Trimestrais das incorporadoras brasileiras MRV, Direcional e Cury.

---

## Contexto

Incorporadoras imobiliárias publicam trimestralmente Prévias Operacionais em seus portais de Relações com Investidores (RI). Esses documentos estão em PDF e não seguem um formato padronizado — cada empresa usa layouts e nomenclaturas próprias para os mesmos indicadores.

Este pipeline automatiza todo o ciclo: descoberta → download → extração semântica via LLM → persistência → exposição via API.

---

## Arquitetura

```
┌─────────────────────────────────────┐
│         APScheduler (diário)        │
└──────────────┬──────────────────────┘
               │ executar_pipeline()
               ▼
┌─────────────────────────────────────────────────────┐
│                    Pipeline ETL                     │
│                                                     │
│  Playwright Scraper → Downloader → PyMuPDF Parser   │
│       → Chunker → LLM Extractor (única chamada)     │
│       → PostgreSQL (Documento + Métrica + Linhagem) │
└─────────────────────────────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│          FastAPI REST API           │
│  GET /health                        │
│  GET /api/conjuntura                │
└─────────────────────────────────────┘
```

### Decisões de design

| Decisão | Motivo |
|---|---|
| Playwright (headless Chromium) | Portais MZ Group renderizam documentos via JavaScript — HTML estático não contém os links |
| LLM única por documento | Triagem e extração unificadas em uma chamada — elimina round-trip extra e reduz custo de tokens |
| Instructor + Pydantic v2 | Extração orientada a schema; zero regex; zero coordenadas de PDF |
| SHA-256 em dois níveis | Hash da URL (deduplicação rápida) + hash do conteúdo (detecta mesmo PDF em URL diferente) |
| APScheduler embutido | Scheduler simples sem infraestrutura extra (sem Airflow, sem Celery) |
| PostgreSQL puro | Sem NoSQL, sem banco vetorial, sem event sourcing |

---

## Fluxo de Dados

```
Portal RI (MRV / Direcional / Cury)
  │
  ▼ Playwright — aguarda JS renderizar, filtra cards por palavra-chave
Lista de PDFLinks (url, empresa)
  │
  ▼ SHA-256 da URL → já existe no BD? → skip
  │
  ▼ Download → SHA-256 do conteúdo → já existe? → remove e skip
  │
  ▼ PyMuPDF → extrai texto por página → Chunker (~2.000 chars/chunk)
  │
  ▼ Seletor de chunks → prioriza chunks com palavras-chave operacionais
  │                      dentro do orçamento de 8.000 chars
  │
  ▼ LLM (única chamada)
  │   ├─ relevante=false → remove arquivo do disco, para
  │   └─ relevante=true  → extrai todas as métricas do contrato
  │
  ▼ UPSERT metricas_operacionais (empresa+ano+trimestre únicos)
  ▼ INSERT linhagem
  ▼ COMMIT
```

---

## Estrutura do Projeto

```
app/
  config.py               # Configuração central (env vars, keywords, empresas)
  main.py                 # Entrypoint: scheduler + uvicorn
  pipeline.py             # Orquestrador ETL principal
  ingestion/
    scraper.py            # Playwright scraper por empresa (MZ Group)
    downloader.py         # Download de PDFs com verificação de content-type
  processing/
    pdf_parser.py         # Extração de texto com PyMuPDF
    chunker.py            # Divisão em blocos de ~2.000 chars
    extractor.py          # Extração semântica via LLM (triagem + dados em 1 chamada)
  schemas/
    operational.py        # Contrato Pydantic (MetricasOperacionais)
  database/
    models.py             # ORM SQLAlchemy (Documento, MetricaOperacional, Linhagem)
    session.py            # Engine e sessão
  api/
    main.py               # FastAPI app factory
    routes.py             # Endpoints REST
  lineage/
    lineage.py            # Registro de linhagem
  utils/
    hashing.py            # SHA-256 (url, bytes, arquivo)
docker-compose.yml
Dockerfile
requirements.txt
```

---

## Contrato Semântico

```python
class MetricasOperacionais(BaseModel):
    empresa: str               # Nome da incorporadora
    ano: int                   # Ano de referência
    trimestre: int             # 1 a 4
    lancamentos_unidades: int | None   # Unidades lançadas
    lancamentos_vgv_mi: float | None   # VGV lançamentos (R$ mi)
    vendas_unidades: int | None        # Unidades vendidas líquidas
    vendas_vgv_mi: float | None        # VGV vendas líquidas (R$ mi)
    entregas_unidades: int | None      # Unidades entregues
    estoque_unidades: int | None       # Estoque total
    estoque_vgv_mi: float | None       # VGV estoque (R$ mi)
    vso: float | None                  # Vendas/Oferta como decimal (0.18 = 18%)
    source_pdf_url: str        # URL de origem
    source_pdf_hash: str       # SHA-256 do arquivo
    extracted_at: datetime     # Timestamp da extração
    pagina_origem: int | None  # Página da tabela principal
```

O LLM extrai apenas valores absolutos do trimestre corrente. Variações YoY, acumulados anuais e destaques de marketing são ignorados. Campos ausentes retornam `None` — nunca são estimados.

O prompt cobre os rótulos alternativos que cada empresa usa para o mesmo dado:

| Campo | Rótulos aceitos |
|---|---|
| `lancamentos_vgv_mi` | "VGV Lancado", "VGV Lancamentos", "Lancamentos (R$ mi)" |
| `vendas_unidades` | "Vendas Liquidas (un)", "Unidades Vendidas", "Contratos Assinados" |
| `vso` | "VSO", "Velocidade de Vendas", "V/O", "Taxa de Absorção" |
| `estoque_vgv_mi` | "VGV Estoque", "Oferta (R$ mi)", "Inventory VGV" |

---

## Banco de Dados

### `documentos`
| Campo | Tipo | Descrição |
|---|---|---|
| id | bigint PK | Auto-incremento |
| empresa | varchar | Nome da empresa |
| source_url | text | URL do PDF |
| sha256 | char(64) unique | Hash do conteúdo |
| caminho_local | text | Path local do arquivo |
| criado_em | timestamptz | Data de ingestão |

### `metricas_operacionais`
Constraint única: `(empresa, ano, trimestre)` — garante no máximo um registro por período por empresa.

| Campo | Tipo |
|---|---|
| empresa, ano, trimestre | identificação do período |
| lancamentos_unidades, lancamentos_vgv_mi | lançamentos |
| vendas_unidades, vendas_vgv_mi | vendas líquidas |
| entregas_unidades | entregas |
| estoque_unidades, estoque_vgv_mi | estoque final |
| vso | velocidade de vendas |

### `linhagem`
Rastreia a proveniência de cada extração: URL de origem, hash do arquivo e página de origem.

---

## API REST

### `GET /health`
```json
{"status": "ok"}
```

### `GET /api/conjuntura`

Parâmetros opcionais: `empresa`, `ano`, `trimestre`

```bash
curl "http://localhost:8000/api/conjuntura"
```

![exec](./docs/exec.png)

Documentação interativa: `http://localhost:8000/docs`

---

## Configuração e Execução

### Pré-requisitos

- Docker e Docker Compose
- Chave de API de um provedor LLM compatível com OpenAI (Groq, OpenAI, Gemini, OpenRouter)

### 1. Configure as variáveis de ambiente

```bash
# Groq (padrão) ou qualquer outra LLM
GROQ_API_KEY: <SUA-API-KEY>
OPENAI_BASE_URL: https://api.groq.com/openai/v1
OPENAI_MODEL: llama-3.3-70b-versatile
```

### 2. Suba os serviços

```bash
docker compose up --build
```

---

## Stack

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.12 |
| Scraping | Playwright (Chromium headless) |
| PDF | PyMuPDF (fitz) |
| LLM | Qualquer provedor OpenAI-compatible (padrão: Groq / LLaMA 3.3) |
| Extração estruturada | Instructor + Pydantic v2 |
| Banco | PostgreSQL 16 |
| ORM | SQLAlchemy 2 |
| API | FastAPI + Uvicorn |
| Scheduler | APScheduler |
| Containers | Docker + Docker Compose |