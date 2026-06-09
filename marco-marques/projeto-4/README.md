# Projeto 4 — Pipeline de UDA para o Setor Habitacional

Pipeline de Engenharia e Análise de Dados Inteligente que coleta prévias operacionais em PDF dos portais de RI (Relações com Investidores) de incorporadoras brasileiras, extrai métricas absolutas via LLM e as serve por uma API REST.

## Arquitetura

```
┌─────────────────────────────────────────────────────────────────┐
│  CAMADA A — Extração Automatizada                               │
│  APScheduler (CronJob diário 08:00)                             │
│      └─► Crawler scrapes portais de RI                         │
│              └─► Idempotência: SHA-256 → consulta SQLite        │
│                      └─► Novo? Baixa PDF e dispara pipeline     │
└─────────────────────────────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────────────┐
│  CAMADA B — Módulo UDA (Processamento)                          │
│  PyMuPDF lê o PDF                                               │
│      └─► Chunking híbrido:                                      │
│           • ≤5 págs → Full-scan                                 │
│           • >5 págs → Chunking semântico (filtro por keywords)  │
│      └─► Claude Haiku extrai JSON estruturado                   │
│      └─► Pydantic valida o contrato semântico                   │
│      └─► Linhagem injetada (URL, SHA-256, timestamp)            │
└─────────────────────────────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────────────┐
│  CAMADA C — API REST (FastAPI)                                  │
│  GET  /api/conjuntura?empresa=MRV&ano=2025&trimestre=3          │
│  GET  /api/empresas                                             │
│  GET  /api/catalogo/documentos   (linhagem)                     │
│  POST /api/pipeline/processar    (ingestão sob demanda)         │
└─────────────────────────────────────────────────────────────────┘
```

## Decisões Arquiteturais

| Decisão | Escolha | Justificativa |
|---|---|---|
| Parser PDF | PyMuPDF (fitz) | Rápido, lida bem com tabelas e PDFs de slides |
| LLM | Claude Haiku 4.5 (Anthropic) | Baixo custo por token, velocidade alta, ótimo para extração estruturada |
| Contrato semântico | Pydantic + JSON Schema no prompt | Validação automática; campos extras rejeitados; `null` explícito para ausentes |
| Chunking | Híbrido Full-scan / Semântico | Full-scan para curtos (≤5 págs); semântico para longos (filtra páginas operacionais) |
| Banco de dados | SQLite | Portável, zero infraestrutura, suficiente para o volume esperado |
| Scheduler | APScheduler CronJob | Leve, sem Redis/Celery; polling diário respeita os servidores das empresas |
| Idempotência | SHA-256 do arquivo | Detecta mesmo arquivo reenviado com nome diferente; evita reprocessamento e custo desnecessário de API |

## Contrato Semântico

O modelo `ResultadoExtracao` (Pydantic) define 13 métricas operacionais:

| Campo | Tipo | Descrição |
|---|---|---|
| `empresa` | str | Nome da incorporadora |
| `ano` / `trimestre` | int / enum | Período de referência |
| `lancamentos_vgv_milhoes` | float? | VGV de lançamentos (R$ mi) |
| `lancamentos_unidades` | int? | Unidades lançadas |
| `vendas_vgv_milhoes` | float? | VGV de vendas contratadas (R$ mi) |
| `vendas_unidades` | int? | Unidades vendidas |
| `vso_percentual` | float? | VSO — Velocidade de Vendas (%) |
| `estoque_vgv_milhoes` | float? | VGV do estoque (R$ mi) |
| `estoque_unidades` | int? | Unidades em estoque |
| `landbank_vgv_milhoes` | float? | VGV do banco de terrenos (R$ mi) |
| `entregas_unidades` | int? | Unidades entregues |
| `receita_liquida_milhoes` | float? | Receita líquida (R$ mi) |
| `margem_bruta_percentual` | float? | Margem bruta (%) |
| `divida_liquida_milhoes` | float? | Dívida líquida (R$ mi) |

Campos de linhagem (`fonte_url`, `fonte_hash_sha256`, `data_processamento`, `nome_arquivo`) são preenchidos exclusivamente pelo pipeline, nunca pelo LLM.

## Instalação e Execução

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Configurar variáveis de ambiente
cp .env.example .env
# Editar .env: adicionar ANTHROPIC_API_KEY

# 3. Iniciar API (executar de dentro de src/)
cd src && uvicorn api:app --reload --port 8000

# 4. Iniciar scheduler em terminal separado (também de dentro de src/)
cd src && python scheduler_daemon.py

# 5. Rodar testes
pytest tests/ -v
```

## Exemplos de Uso da API

```bash
# Consultar todas as métricas da MRV em 2025
curl "http://localhost:8000/api/conjuntura?empresa=MRV&ano=2025"

# Consultar 3T25 de todas as empresas
curl "http://localhost:8000/api/conjuntura?ano=2025&trimestre=3"

# Processar um PDF sob demanda
curl -X POST "http://localhost:8000/api/pipeline/processar" \
  -H "Content-Type: application/json" \
  -d '{"url_pdf": "https://ri.mrv.com.br/previa-3t25.pdf", "empresa": "MRV"}'

# Ver linhagem completa dos documentos
curl "http://localhost:8000/api/catalogo/documentos"
```

## Estrutura do Projeto

```
projeto-4/
├── src/
│   ├── models.py            # Contrato semântico Pydantic
│   ├── extractor.py         # Chunking + LLM + validação
│   ├── catalog.py           # SQLite: catálogo e linhagem
│   ├── crawler.py           # Scraping dos portais de RI
│   ├── scheduler_daemon.py  # CronJob de polling diário
│   └── api.py               # FastAPI REST
├── tests/
│   └── test_pipeline.py     # 18 testes unitários
├── docs/
│   └── relatorio-entrega.md
├── data/                    # PDFs baixados + catalog.db (gitignore)
├── requirements.txt
└── .env.example
```
