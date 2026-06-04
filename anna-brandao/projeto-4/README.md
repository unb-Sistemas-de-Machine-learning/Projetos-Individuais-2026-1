# Projeto 4 — Pipeline de UDA: Setor Habitacional

**Disciplina:** Gerência de Configuração e Evolução de Software (GCES) — 2026/1  
**Aluna:** Anna Brandão  
**Objetivo:** Pipeline end-to-end que coleta PDFs de Relações com Investidores (RI) de incorporadoras, extrai dados operacionais via LLM e os serve por API REST.

---

## Arquitetura

```
┌─────────────────────────────────────────────────────────────┐
│                    Pipeline UDA                             │
│                                                             │
│  ┌──────────────┐    ┌───────────────┐    ┌─────────────┐  │
│  │  Collector   │───▶│   Extractor   │───▶│   Catalog   │  │
│  │  (Scraper +  │    │  (PyMuPDF +   │    │  (SQLite +  │  │
│  │  APScheduler)│    │   GPT-4o +    │    │  Linhagem)  │  │
│  │              │    │   Instructor) │    │             │  │
│  └──────────────┘    └───────────────┘    └──────┬──────┘  │
│                                                   │         │
│                                           ┌───────▼──────┐  │
│                                           │   FastAPI    │  │
│                                           │   REST API   │  │
│                                           └──────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### Decisões de design

**Estratégia de chunking: Full-Scan**  
As prévias operacionais das incorporadoras são documentos curtos (1–15 páginas). Enviar o texto integral para o GPT-4 maximiza o contexto disponível para encontrar dados em tabelas que cruzam páginas, sem a complexidade de um pipeline RAG. Custo estimado por documento: ~$0.02–$0.10 com `gpt-4o`.

**Motor de extração nativa (PyMuPDF + GPT-4o + Instructor)**  
Optou-se por implementação nativa em vez de frameworks declarativos (LOTUS, DocETL) para maior controle sobre o contrato semântico e a validação de dados. O Instructor força o GPT-4 a retornar JSON validado pelo schema Pydantic, eliminando parsing manual.

**Gatilho: Polling com APScheduler**  
Os portais de RI brasileiros não expõem RSS/Webhooks. O polling diário é suficiente para o ciclo trimestral de publicações e respeitoso com os servidores das empresas.

---

## Estrutura do projeto

```
anna-brandao/projeto-4/
├── main.py                  # Ponto de entrada (API + Scheduler)
├── requirements.txt
├── .env.example
├── src/
│   ├── models.py            # Contrato Semântico (Pydantic)
│   ├── catalog.py           # Catálogo de Dados e Linhagem (SQLite)
│   ├── extractor.py         # Motor de extração (PyMuPDF + GPT-4)
│   ├── collector.py         # Scrapers de RI + APScheduler
│   └── api.py               # FastAPI REST
├── data/                    # Banco SQLite (gitignored)
└── tests/
    └── test_pipeline.py
```

---

## Como executar

### 1. Instalar dependências

```bash
pip install -r requirements.txt
```

### 2. Configurar variáveis de ambiente

```bash
cp .env.example .env
# Editar .env e adicionar OPENAI_API_KEY
```

### 3. Iniciar o pipeline

**Opção A — Pipeline completo** (requer `OPENAI_API_KEY` válida no `.env`):

```bash
python main.py
```

O pipeline irá:
1. Iniciar a coleta imediata nas RIs de MRV, Direcional e Tenda
2. Agendar coletas subsequentes a cada 24h
3. Disponibilizar a API em `http://localhost:8000`

**Opção B — Só a API** (sem scheduler, sem necessidade de API key):

```bash
uvicorn src.api:app --reload
```

Útil para validar os endpoints com dados já existentes no banco ou inseridos manualmente.

### 3.1. Rodar os testes (não requer API key)

```bash
pytest tests/ -v
```

Todos os 23 testes passam sem necessidade de chave de API.

### 4. Acessar a documentação da API

```
http://localhost:8000/docs
```

---

## Endpoints da API

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| GET | `/api/conjuntura` | Dados filtráveis por empresa/ano/trimestre |
| GET | `/api/conjuntura/{id}` | Registro individual |
| GET | `/api/catalogo` | PDFs processados com linhagem |
| POST | `/api/ingestao/manual` | Processar PDF por URL |
| GET | `/api/status` | Saúde do pipeline |

### Exemplos de consulta

```bash
# Dados da MRV no 3T25
curl "http://localhost:8000/api/conjuntura?empresa=MRV&ano=2025&trimestre=3"

# Todos os dados de 2025
curl "http://localhost:8000/api/conjuntura?ano=2025"

# Ingestão manual de um PDF
curl -X POST "http://localhost:8000/api/ingestao/manual" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://ri.mrv.com.br/previasoperacionais/3T25.pdf", "empresa": "MRV"}'
```

---

## Contrato Semântico

O schema Pydantic em `src/models.py` define o contrato entre o LLM e o banco:

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `empresa` | str | Nome da incorporadora |
| `ano` | int | Ano do trimestre |
| `trimestre` | int (1–4) | Trimestre |
| `lancamentos_unidades` | int \| null | Unidades lançadas (absoluto) |
| `lancamentos_vgv_mi` | float \| null | VGV lançamentos (R$ mi) |
| `vendas_unidades` | int \| null | Unidades vendidas (absoluto) |
| `vendas_vgv_mi` | float \| null | VGV vendas (R$ mi) |
| `entregas_unidades` | int \| null | Unidades entregues (absoluto) |
| `estoque_unidades` | int \| null | Estoque (absoluto) |
| `estoque_vgv_mi` | float \| null | VGV estoque (R$ mi) |
| `source_pdf_url` | str | URL do PDF de origem (linhagem) |
| `source_pdf_hash` | str | SHA-256 do PDF (idempotência) |
| `extracted_at` | datetime | Timestamp da extração |

**Blindagens contra alucinações:**
- Campos ausentes → `null` obrigatório (nunca estimado)
- VGV > R$ 500 bilhões → erro de validação (detecta confusão de unidade)
- `temperature=0` na chamada ao LLM → determinismo máximo
- `max_retries=2` no Instructor → reprocessamento automático se JSON inválido

---

## Idempotência e Linhagem

Cada PDF passa por verificação dupla antes de ser enviado ao LLM:

1. **Hash da URL** (antes do download) → evita downloads desnecessários
2. **Hash SHA-256 do conteúdo** (após download) → detecta PDFs com URLs diferentes mas conteúdo igual

A tabela `PDFCatalog` no banco registra cada documento com:
- `sha256`, `url`, `empresa`, `descoberto_em`, `processado_em`, `status`

Cada registro operacional em `RegistroOperacional` contém `source_pdf_url` e `source_pdf_hash`, garantindo rastreabilidade completa do dado ao PDF original.

---

## Testes

```bash
# Testar extração com o boletim de exemplo
python -m pytest tests/ -v

# Testar manualmente com o boletim 3T25
python -c "
from src.extractor import PDFExtractor
e = PDFExtractor()
r = e.extrair_arquivo_local('exemplo_Boletim_Conjuntura_2025_3T.pdf')
print(r)
"
```

---

## Empresas cobertas

| Empresa | Portal RI | Status |
|---------|-----------|--------|
| MRV | ri.mrv.com.br | ✅ Scraper implementado |
| Direcional | ri.direcional.com.br | ✅ Scraper implementado |
| Tenda | ri.construtora-tenda.com | ✅ Scraper implementado |
