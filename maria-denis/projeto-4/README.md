# Pipeline UDA — Conjuntura Habitacional

Pipeline auditável de extração de métricas operacionais e financeiras de
incorporadoras de imóveis brasileiras a partir de documentos de RI (prévias
operacionais, releases de resultado, apresentações de investidores).

## Motivação

Incorporadoras publicam seus resultados em PDFs com layouts heterogêneos — boletins
em tabela e apresentações em slide. Extrair dados comparáveis entre empresas e
trimestres manualmente é lento e sujeito a erro. Este pipeline automatiza a extração
usando a Claude API com structured outputs, garantindo que os dados sigam um contrato
semântico rígido antes de entrar no catálogo.

## Arquitetura

```
[Páginas de RI] → scraper.py → [PDF bytes]
                                    ↓
                              hasher.py (SHA-256)
                                    ↓ (só documentos novos)
                            pdf_parser.py (chunking)
                                    ↓
                          llm_extractor.py (Claude API)
                                    ↓
                             orm.py → SQLite/Postgres
                                    ↓
                            api/main.py (FastAPI)
```

### Camadas

| Módulo | Responsabilidade |
|--------|-----------------|
| `app/ingestion/companies.py` | Cadastro estático das incorporadoras monitoradas |
| `app/ingestion/scraper.py` | Descoberta de PDFs nas páginas de RI via heurística |
| `app/extraction/hasher.py` | Idempotência via hash SHA-256 (evita reprocessar) |
| `app/extraction/pdf_parser.py` | Extração de texto e chunking (full-scan vs. semântico) |
| `app/extraction/llm_extractor.py` | Chamada à Claude API com forced tool call |
| `app/models/schema.py` | Contrato semântico Pydantic (validação de entrada) |
| `app/models/orm.py` | Catálogo ORM SQLAlchemy (persistência) |
| `app/pipeline.py` | Orquestração do fluxo completo |
| `app/api/main.py` | API REST FastAPI com Swagger UI em `/docs` |
| `app/ingestion/scheduler.py` | Polling periódico via APScheduler |

## Como rodar

### 1. Configuração

```bash
cp .env.example .env
# Editar .env:
#   ANTHROPIC_API_KEY=sk-ant-...   (obrigatório para extração)
#   DATABASE_URL=sqlite:///./data/conjuntura.db   (padrão)
#   POLLING_INTERVAL_HOURS=24
```

### 2. Instalar dependências

```bash
pip install -r requirements.txt
```

### 3. Executar os testes (sem API key ou PDFs reais)

```bash
pytest tests/ -v
```

### 4. Subir a API

```bash
uvicorn app.api.main:app --reload
```

Acessar `http://localhost:8000/docs` para a documentação interativa (Swagger UI).

### 5. Processar um documento manualmente

```python
from app.pipeline import processar_documento

processar_documento(
    url="https://ri.mrv.com.br/previa-1t26.pdf",
    nome="Prévia operacional MRV 1T26",
    empresa="MRV",
)
```

### 6. Iniciar o polling contínuo

```bash
python -m app.ingestion.scheduler
```

## Endpoints da API

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| GET | `/api/conjuntura` | Métricas do catálogo (filtros: empresa, ano, trimestre, paginação) |
| GET | `/api/documentos/{id}/linhagem` | Rastreia a origem de um documento processado |
| GET | `/docs` | Swagger UI com documentação interativa |

## Contrato semântico (schema.py)

Campos extraídos para cada combinação (empresa, ano, trimestre):

- `lancamentos_rs_milhoes` — valor absoluto em R$ mi (nunca variação %)
- `vendas_liquidas_rs_milhoes` — valor absoluto em R$ mi
- `unidades_lancadas` — número absoluto de unidades
- `unidades_vendidas` — número absoluto de unidades
- `vso_percentual` — percentual (0–100), único indicador aceito como %
- `geracao_caixa_rs_milhoes` — positivo = geração, negativo = queima
- `divida_liquida_rs_milhoes` — em R$ mi ao final do trimestre
- `margem_bruta_percentual` — percentual (0–100)
- `lucro_liquido_rs_milhoes` — positivo = lucro, negativo = prejuízo
- `confianca_extracao` — ALTA / MEDIA / BAIXA (usado no filtro de revisão)
- `pagina_fonte` — número da página de onde os dados foram extraídos

## Trocar para Postgres em produção

Basta alterar `DATABASE_URL` no `.env`:

```
DATABASE_URL=postgresql://usuario:senha@host:5432/conjuntura
```

Nenhuma outra alteração de código é necessária — o ORM SQLAlchemy é agnóstico ao dialeto.

## Limitações conhecidas

- **Scraper:** páginas que carregam PDFs via JavaScript/SPA podem não ser descobertas
  com `requests` + BeautifulSoup. Solução: trocar por Playwright (registrar como ADR
  se adotado).
- **Fallback de imagem:** páginas com dados embutidos em gráficos são sinalizadas
  (`paginas_para_fallback_imagem`), mas o envio multimodal real ao LLM ainda não está
  implementado — ver ADR-0004.
- **Agendador:** o APScheduler não persiste estado entre reinicializações. Para produção,
  usar GitHub Actions agendado ou Celery — ver ADR-0005.
- **Validação com PDFs reais:** a extração não foi validada com documentos reais por
  falta de chave de API ativa no ambiente de desenvolvimento — ver
  `docs/notas-de-validacao.md`.

## Decisões de arquitetura (ADRs)

Ver `docs/adr/` para o registro completo:

- [ADR-0001](docs/adr/0001-escolha-do-llm-claude.md) — Claude API com forced tool call
- [ADR-0002](docs/adr/0002-banco-sqlite-para-desenvolvimento.md) — SQLite no desenvolvimento
- [ADR-0003](docs/adr/0003-chunking-hibrido-full-scan-semantico.md) — Chunking híbrido
- [ADR-0004](docs/adr/0004-fallback-de-imagem-para-slides.md) — Fallback multimodal
- [ADR-0005](docs/adr/0005-agendador-apscheduler-poc.md) — APScheduler para PoC

## Estrutura do repositório

```
projeto-4/
├── app/
│   ├── api/main.py          # FastAPI endpoints
│   ├── extraction/
│   │   ├── hasher.py        # Idempotência SHA-256
│   │   ├── llm_extractor.py # Extração via Claude API
│   │   └── pdf_parser.py    # Chunking full-scan/semântico
│   ├── ingestion/
│   │   ├── companies.py     # Incorporadoras monitoradas
│   │   ├── scraper.py       # Descoberta de PDFs
│   │   └── scheduler.py     # Polling periódico
│   ├── models/
│   │   ├── orm.py           # Catálogo ORM
│   │   └── schema.py        # Contrato semântico Pydantic
│   ├── config.py            # Configuração via env vars
│   ├── database.py          # Engine e sessão SQLAlchemy
│   └── pipeline.py          # Orquestração
├── docs/
│   ├── adr/                 # Architectural Decision Records
│   └── notas-de-validacao.md
├── tests/                   # 30 testes automatizados
├── .env.example
├── CHANGELOG.md
├── CONTRIBUTING.md
├── plan.md
└── requirements.txt
```
