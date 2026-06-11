# Pipeline UDA — Conjuntura do Setor Habitacional

Pipeline de Análise de Dados Não Estruturados (UDA) para extração automática de prévias operacionais de incorporadoras via LLM local (Ollama), com API REST para o Boletim de Conjuntura do Ministério das Cidades.

> **Sem custos de API.** O LLM roda inteiramente na sua máquina via Ollama.

## Estrutura do projeto

```
projeto-4/
├── extractor.py      # Motor UDA: parsing do PDF + Ollama + persistência
├── models.py         # Contrato Semântico (Pydantic) — valida antes de salvar
├── api.py            # API REST (FastAPI)
├── watcher.py        # Gatilho de ingestão (polling/cron)
├── requirements.txt
├── pdfs/             # Coloque aqui os PDFs das prévias operacionais
└── data/             # Banco SQLite criado automaticamente (catalogo.db)
```

## Pré-requisito: instalar o Ollama

### Mac / Linux
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2
```

### Windows
Baixe o instalador em https://ollama.com/download e depois no terminal:
```bash
ollama pull llama3.2
```

> Outros modelos que funcionam bem: `mistral`, `llama3.1`, `gemma2`. Para trocar, edite a variável `OLLAMA_MODEL` no topo de `extractor.py`.

## Como rodar

### 1. Instalar dependências Python

```bash
pip install -r requirements.txt
```

### 2. Garantir que o Ollama está rodando

```bash
ollama serve   # deixe esse terminal aberto
```

### 3. Processar os PDFs da pasta `pdfs/`

```bash
python extractor.py
```

### 4. Subir a API

```bash
uvicorn api:app --reload
```

Documentação interativa: `http://localhost:8000/docs`

### 5. (Opcional) Watcher contínuo

```bash
python watcher.py
```

Para agendar via cron (a cada 6h):
```
0 */6 * * * cd /caminho/projeto-4 && python watcher.py >> watcher.log 2>&1
```

## Endpoints da API

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | `/api/conjuntura` | Consulta dados filtrados |
| GET | `/api/catalogo` | Lista PDFs processados com linhagem |
| POST | `/api/processar` | Dispara pipeline para um PDF manualmente |

### Exemplos

```bash
GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3
GET /api/conjuntura?ano=2025
GET /api/catalogo
POST /api/processar?arquivo=mrv_1t26.pdf&fonte_url=https://ri.mrv.com.br/...
```

## Arquitetura

### Camada 1 — Extração (extractor.py)
- **Parsing**: PyMuPDF (Full-Scan) extrai o texto sem depender de coordenadas fixas
- **Idempotência**: SHA-256 do arquivo é checado antes de chamar o LLM — PDFs já processados são ignorados
- **LLM**: Ollama roda localmente, sem internet, sem custo

### Camada 2 — Contrato Semântico (models.py)
- Pydantic valida empresa, ano, trimestre e converte percentuais para float
- Valores ausentes são `null`, nunca inventados pelo modelo

### Camada 3 — Catálogo e Linhagem (SQLite)
- Toda linha do banco referencia `catalogo_id` com arquivo e URL de origem

### Camada 4 — API REST (api.py)
- FastAPI com filtros por empresa, ano e trimestre
- Linhagem retornada junto com os dados

## Decisões de Arquitetura (ADR)

**Ollama (local) vs API paga**: Escolhido Ollama para eliminar dependência de chaves de API e custos variáveis. Modelos como `llama3.2` e `mistral` são suficientes para extração estruturada de tabelas curtas.

**Full-Scan vs Chunking**: Full-Scan porque prévias operacionais têm 1–2 páginas. O custo de tokens é desprezível localmente e a implementação é mais simples e robusta.

**PyMuPDF**: Melhor extração de texto em PDFs com tabelas e múltiplas colunas.

**Pydantic como filtro de qualidade**: Garante que nenhuma alucinação do LLM chega ao banco.
