# Como rodar o projeto

Pipeline de UDA (Unstructured Data Analysis) para extração automatizada de prévias operacionais de construtoras em PDF, processamento via LLM (Gemini) e exposição via API REST.

## Pré-requisitos

- Python 3.12+
- Git

---

## 1. Clonar e entrar na pasta

```bash
git clone <url-do-repo>
cd Projetos-Individuais-2026-1/arthur-gomes-oliveira/projeto-4
```

---

## 2. Criar ambiente virtual e instalar dependências

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
pip install pytest                 # para rodar os testes
```

---

## 3. Configurar variáveis de ambiente

```bash
cp .env.example .env
```

Abra o `.env` e preencha:

```env
GEMINI_API_KEY=AIza...            # obrigatório — chave da Google AI Studio
DATABASE_URL=sqlite:///./uda.db
POLLING_INTERVAL_HOURS=24
LOG_LEVEL=INFO
GEMINI_MODEL=gemini-2.5-flash-lite
LAYOUT2_PDF_URL=https://api.mziq.com/mzfilemanager/v2/d/4b56353d-d5d9-435f-bf63-dcbf0a6c25d5/9d9c8de1-c30a-0260-a69f-5c1c06219644?origin=2
```

> A `GEMINI_API_KEY` é obtida em [aistudio.google.com](https://aistudio.google.com). O modelo `gemini-2.5-flash-lite` é gratuito. A `LAYOUT2_PDF_URL` já está preenchida com a Prévia Operacional MRV 1T26.

---

## 4. Inicializar o banco de dados

```bash
python3 -m app.database.session
```

Saída esperada: `Banco de dados inicializado.`

---

## 5. Rodar a API

```bash
uvicorn app.main:app --reload --port 8000
```

Acesse a documentação interativa em: `http://localhost:8000/docs`

---

## 6. Testar os endpoints

### Health check
```bash
curl http://localhost:8000/health
# {"status": "ok"}
```

### Processar um PDF manualmente
```bash
curl -X POST http://localhost:8000/api/processar \
  -H "Content-Type: application/json" \
  -d '{"url": "https://api.mziq.com/mzfilemanager/v2/d/4b56353d-d5d9-435f-bf63-dcbf0a6c25d5/9d9c8de1-c30a-0260-a69f-5c1c06219644?origin=2", "empresa": "MRV"}'
```

Retorna `"status": "processado"` na primeira vez e `"status": "duplicado"` se rodar de novo com o mesmo PDF (idempotência por SHA-256).

### Consultar dados extraídos
```bash
# todos os dados
curl "http://localhost:8000/api/conjuntura"

# filtrado por empresa, ano e trimestre
curl "http://localhost:8000/api/conjuntura?empresa=MRV&ano=2026&trimestre=1T"

# registro específico por id
curl "http://localhost:8000/api/conjuntura/1"
```

### Catálogo de documentos processados (linhagem)
```bash
curl "http://localhost:8000/api/catalogo"
```

---

## 7. Rodar os testes unitários

```bash
python3 -m pytest tests/test_contracts.py tests/test_api.py tests/test_pdf_parser.py -v
```

Saída esperada: **15 passed**.

---

## 8. Rodar o teste de resiliência com 2 layouts

Demonstra que o pipeline processa dois formatos de PDF completamente diferentes sem alteração de código:

- **Layout 1** — Boletim de Conjuntura 3T25 (tabela institucional, só percentuais → `dados_incompletos=True`)
- **Layout 2** — Prévia Operacional MRV 1T26 (slides com imagens → valores extraídos via visão do Gemini)

```bash
python3 -m tests.teste_2_layouts
```

---

## 9. Rodar o scheduler (polling automático)

Varre os portais de RI das construtoras a cada `POLLING_INTERVAL_HOURS` horas e processa PDFs novos automaticamente:

```bash
python3 -m app.scraper.scheduler
```

> Execute em um terminal separado enquanto a API está rodando.

---

## Alternativa: Docker

Sobe a API e o scheduler juntos com um único comando:

```bash
docker compose up --build
```

O banco de dados fica persistido em `./data/uda.db` fora dos containers.

---

## Estrutura resumida

```
projeto-4/
├── app/
│   ├── api/routes.py          # endpoints REST
│   ├── pipeline/
│   │   ├── contracts.py       # contrato semântico Pydantic
│   │   ├── pdf_parser.py      # extração de texto + imagem (PyMuPDF)
│   │   ├── llm_extractor.py   # chamada multimodal ao Gemini
│   │   └── deduplicator.py    # idempotência SHA-256
│   ├── scraper/
│   │   ├── scheduler.py       # APScheduler (polling periódico)
│   │   ├── poller.py          # varredura dos portais de RI
│   │   └── sources.py         # URLs das construtoras monitoradas
│   └── database/
│       ├── models.py          # tabelas SQLAlchemy
│       ├── session.py         # configuração do banco
│       └── crud.py            # operações de leitura/escrita
└── tests/
    ├── test_contracts.py
    ├── test_api.py
    ├── test_pdf_parser.py
    └── teste_2_layouts.py     # teste de resiliência com 2 PDFs reais
```
