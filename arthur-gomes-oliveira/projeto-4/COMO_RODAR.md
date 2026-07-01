# Guia de Avaliação — Pipeline UDA

Este documento é um passo a passo para o avaliador verificar cada requisito e critério de avaliação da especificação do desafio.

---

## 0. Setup inicial

### Opção A — Docker (recomendado)

```bash
git clone https://github.com/arthurgomes1290/Projetos-Individuais-2026-1.git
cd Projetos-Individuais-2026-1/arthur-gomes-oliveira/projeto-4
cp .env.example .env
```

Edite o `.env` e coloque sua `GEMINI_API_KEY` (obter em [aistudio.google.com](https://aistudio.google.com)).

```bash
docker compose up --build
```

Sobe API (porta 8000) e scheduler juntos. Documentação interativa em `http://localhost:8000/docs`.

### Opção B — Local (sem Docker)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install pytest
cp .env.example .env  # edite com sua GEMINI_API_KEY
python3 -m app.database.session
uvicorn app.main:app --reload --port 8000
```

---

## 1. Componentes obrigatórios da solução

A spec exige três camadas arquiteturais rigorosamente presentes:

### 1.1 Camada de Extração de Dados — `app/pipeline/`

| Arquivo | Responsabilidade |
|---|---|
| `pdf_parser.py` | Extrai texto e renderiza cada página como imagem PNG (PyMuPDF a 150 dpi) |
| `llm_extractor.py` | Envia conteúdo multimodal (texto + imagens) ao Gemini com contrato Pydantic |
| `deduplicator.py` | Calcula SHA-256 e verifica no catálogo antes de chamar o LLM |

**Justificativa da abordagem (Full-Scan por página):** documentos de RI são curtos (5-20 páginas). Chunking semântico exigiria heurísticas por empresa e quebraria a resiliência. Full-Scan por página preserva contexto visual das tabelas/slides e mantém robustez a mudanças de layout.

### 1.2 Contrato Semântico dos Dados — `app/pipeline/contracts.py`

Modelo Pydantic v2 com `@model_validator` que atua como filtro ativo:

- Campos obrigatórios: `empresa`, `ano`, `trimestre` (rejeita se ausentes)
- Trimestre restrito a Enum `1T`, `2T`, `3T`, `4T`
- Rejeita valores monetários negativos
- Marca `dados_incompletos=True` quando todas as métricas são NULL (documento só tem percentuais)

### 1.3 Catálogo de Dados e Linhagem — `app/database/models.py`

Duas tabelas:

- `dados_operacionais` — dados extraídos + linhagem (`fonte_url`, `hash_documento`, `data_coleta`) em cada registro
- `documentos_catalogo` — histórico de todos os documentos processados com `status` (`processado`, `duplicado`, `erro_validacao`, `dados_incompletos`) e `erro_detalhe` para auditoria

**Verificação:**
```bash
curl http://localhost:8000/health
# {"status": "ok"}
```

---

## 2. Escopo técnico A — Extração automatizada e contínua

### 2.1 Gatilho de Ingestão (Polling)

Estratégia escolhida: **CronJob via APScheduler** (`app/scraper/scheduler.py`), com intervalo configurável em `POLLING_INTERVAL_HOURS`.

O poller (`app/scraper/poller.py`) varre 4 construtoras configuradas em `sources.py` (MRV, Direcional, Cury, Tenda), procura links de PDF com palavras-chave (`prévia`, `operacional`, `resultado`) e dispara o pipeline.

**Verificação:** Ao subir com Docker, o serviço `scheduler` executa uma varredura inicial e loga cada portal visitado.

### 2.2 Idempotência (SHA-256)

Antes de qualquer chamada ao LLM, o pipeline:
1. Calcula `hashlib.sha256(pdf_bytes).hexdigest()`
2. Consulta `DocumentoCatalogo` — se hash existe, retorna `{"status": "duplicado"}` sem gastar tokens

**Como verificar:**

Acesse `http://localhost:8000/docs` → **POST /api/processar-arquivo**:
- `empresa`: `MRV`
- `arquivo`: faça upload do PDF da MRV (baixe manualmente de `api.mziq.com/.../9d9c8de1-c30a-0260-a69f-5c1c06219644?origin=2`)
- **Execute** duas vezes

Na primeira: `{"status": "processado", ...}`. Na segunda: `{"status": "duplicado", "hash_documento": "..."}`.

---

## 3. Escopo técnico B — Processamento dos dados

### 3.1 Estratégia de Segmentação (Chunking & Parsing)

**Escolhida:** Full-Scan por página com filtro heurístico prévio.

- `_pagina_tem_dados()` descarta páginas com menos de 3 dígitos (capa, índice, créditos)
- Cada página aprovada é enviada como (texto + imagem) ao modelo

**Justificativa vs. alternativas:**

| Alternativa | Por que não |
|---|---|
| LOTUS (`sem_extract`) | Overhead de indexação vetorial não compensa para PDFs curtos |
| DocETL (multi-agente) | Complexidade desnecessária para docs de 5-20 páginas |
| Palimpzest | Sem estabilidade de produção |

### 3.2 Extração (Solução Nativa)

Stack: **PyMuPDF + Gemini API multimodal** (`gemini-2.5-flash-lite` por padrão, configurável em `GEMINI_MODEL`).

Uso de visão do LLM é crítico: a Prévia MRV tem tabelas renderizadas como gráficos vetoriais dentro dos slides. Sem visão, o PyMuPDF só extrai cabeçalhos como "LANÇAMENTOS [R$ milhões]" mas nenhum número.

### 3.3 Contrato Semântico como Filtro de Revisão e Qualidade

**Fluxo de validação:**

```
LLM retorna JSON
    │
    ▼
Pydantic valida
    │
   ├─── válido ────► DadoOperacional (banco) + DocumentoCatalogo (status="processado")
    │
   └─── inválido ──► DocumentoCatalogo (status="erro_validacao", erro_detalhe=json_bruto)
                     Banco de dados NÃO é contaminado
```

**Como verificar a robustez do contrato:**

```bash
docker exec projeto-4-api-1 python3 -m pytest tests/test_contracts.py -v
```

Deve retornar **6/6 passed**, cobrindo: aceite de dados válidos, aceite de métricas parcialmente nulas, marcação de `dados_incompletos`, rejeição de valores negativos, rejeição de trimestre inválido, rejeição de empresa ausente.

---

## 4. Escopo técnico C — Camada de Serviço (API)

Acesse `http://localhost:8000/docs` para a documentação interativa OpenAPI.

| Endpoint | Descrição |
|---|---|
| `GET /health` | Health check |
| `GET /api/conjuntura` | Lista dados filtrados por `empresa`, `ano`, `trimestre` |
| `GET /api/conjuntura/{id}` | Detalhe de um registro com linhagem completa |
| `GET /api/catalogo` | Todos os documentos processados (auditoria e linhagem) |
| `POST /api/processar` | Processa PDF via URL |
| `POST /api/processar-arquivo` | Processa PDF via upload de arquivo |

**Exemplo (formato exato exigido pela spec):**

```
GET /api/conjuntura?empresa=MRV&ano=2026&trimestre=1T
```

---

## 5. Critérios de avaliação — como verificar cada um

### 5.1 Qualidade do Contrato Semântico

**Verificação técnica:**
```bash
docker exec projeto-4-api-1 python3 -m pytest tests/test_contracts.py tests/test_api.py tests/test_pdf_parser.py -v
```
Esperado: **15 passed**.

**Prompt (llm_extractor.py) blinda contra alucinações com regras explícitas:**
1. Só valores absolutos (nunca percentuais)
2. Null quando ausente (nunca inventar)
3. Conversão explícita de unidades (R$ mil / milhões / bilhões)
4. Ignorar métricas de marketing
5. Trimestre do período de referência (não da publicação)
6. Nome oficial da empresa
7. Schema JSON estrito
8. Análise de imagens em documentos com layout de slides

### 5.2 Resiliência contra Variações de Layout (obrigatório: 2 layouts)

**Layout 1 — Boletim de Conjuntura 3T25** (formato tabular institucional)

Em `/docs` → **POST /api/processar-arquivo**:
- `empresa`: `Boletim Conjuntura`
- `arquivo`: `../projeto-individual-4/exemplo_Boletim_Conjuntura_2025_3T.pdf`

Resposta esperada: `{"status": "processado", "empresa": "MRV" (ou outra construtora identificada), ..., "dados_incompletos": true}`.

> O boletim só contém percentuais de variação, portanto todas as métricas retornam NULL. O contrato semântico corretamente marca `dados_incompletos=true` e persiste no catálogo para auditoria — sem contaminar o banco com valores inventados.

**Layout 2 — Prévia Operacional MRV 1T26** (formato slides com gráficos)

Baixe o PDF em `api.mziq.com/mzfilemanager/v2/d/4b56353d-d5d9-435f-bf63-dcbf0a6c25d5/9d9c8de1-c30a-0260-a69f-5c1c06219644?origin=2` e faça upload em **POST /api/processar-arquivo** com `empresa`=`MRV`.

Resposta esperada: valores absolutos extraídos (`lancamentos_valor: 2915.0`, `unidades_lancadas: 10386`) — obtidos via visão do LLM sobre as imagens das páginas.

**Prova de resiliência:** o mesmo `llm_extractor.py` processa os dois formatos sem alteração de código por empresa. A robustez vem do LLM + prompt, não de regras específicas.

### 5.3 Extração de Valores Absolutos

O prompt (regra 1 e 4) proíbe explicitamente retornar percentuais. Verificação:

```
GET /api/conjuntura?empresa=MRV&ano=2026&trimestre=1T
```

Os campos numéricos retornados são valores brutos em R$ mil (ou unidades), nunca porcentagens de variação (`+15%`, `-32%`) mesmo quando esses percentuais dominam visualmente o documento.

### 5.4 Modelagem Temporal e API

**Modelagem temporal:**
- Enum `Trimestre` com apenas `1T`, `2T`, `3T`, `4T` — rejeita "5T", "Q1", etc.
- Campos `ano` (int) e `trimestre` (string) indexados no banco
- `data_coleta` em ISO 8601 UTC para rastreabilidade temporal do processamento

**Clareza da API:**
- Documentação OpenAPI automática em `/docs`
- Parâmetros de filtro conforme spec: `empresa`, `ano`, `trimestre`
- Paginação com `page` e `limit`
- Códigos HTTP semânticos: 200 (ok), 202 (aceito), 404 (não encontrado), 422 (contrato rejeitou)

---

## 6. Rodar testes automatizados

```bash
# Com Docker rodando:
docker exec projeto-4-api-1 python3 -m pytest tests/ -v --ignore=tests/teste_2_layouts.py

# Sem Docker:
python3 -m pytest tests/ -v --ignore=tests/teste_2_layouts.py
```

Esperado: **15 passed**.

Para rodar o teste de integração dos 2 layouts (requer PDF do boletim local e `LAYOUT2_PDF_URL` configurada em `.env`):

```bash
python3 -m tests.teste_2_layouts
```

---

## 7. Estrutura de arquivos

```
projeto-4/
├── app/
│   ├── api/routes.py          # endpoints REST
│   ├── pipeline/
│   │   ├── contracts.py       # contrato semântico Pydantic
│   │   ├── pdf_parser.py      # extração texto+imagem (PyMuPDF)
│   │   ├── llm_extractor.py   # chamada multimodal ao Gemini
│   │   └── deduplicator.py    # idempotência SHA-256
│   ├── scraper/
│   │   ├── scheduler.py       # APScheduler (polling periódico)
│   │   ├── poller.py          # varredura dos portais de RI
│   │   └── sources.py         # URLs das construtoras
│   └── database/
│       ├── models.py          # tabelas SQLAlchemy
│       ├── session.py         # configuração do banco
│       └── crud.py            # operações leitura/escrita
├── tests/
│   ├── test_contracts.py
│   ├── test_api.py
│   ├── test_pdf_parser.py
│   └── teste_2_layouts.py     # teste de resiliência com 2 PDFs reais
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```
