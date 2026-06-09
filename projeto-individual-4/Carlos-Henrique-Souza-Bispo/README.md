# Pipeline UDA - Setor Habitacional

Implementacao das SKILLs do projeto individual 4: coleta PDFs de previas operacionais em portais de RI, extrai metricas com Gemini, valida via contrato Pydantic, registra linhagem em SQLite e serve os dados por FastAPI.

## Como rodar

```powershell
cd C:\Users\Carlos\Documents\Projetos-Individuais-2026-1\projeto-individual-4\Carlos-Henrique-Souza-Bispo
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edite `.env` com `GEMINI_API_KEY`. Nao commite sua chave real.

Se o Gemini retornar erro de quota/limite, sua conta/projeto pode estar sem credito, limite ou billing ativo.
Se retornar `503` ou alta demanda, o pipeline tenta `UDA_LLM_FALLBACK_MODELS=gemini-2.5-flash-lite` automaticamente.
Para testar a API local sem chamar o Gemini, coloque no `.env`:

```bash
UDA_LLM_PROVIDER=mock
```

O modo `mock` cria um registro demonstrativo com confianca baixa e metricas nulas; use `UDA_LLM_PROVIDER=gemini` para a extracao real.

Subir API e frontend:

```powershell
python -m uvicorn api.app:app --reload --port 8000
```

Abra o painel:

```text
http://127.0.0.1:8000/
```

## Fontes do webscraping

O scraper busca previas operacionais diretamente em portais de RI/Central de Resultados:

| Empresa | Fonte configurada |
|---------|-------------------|
| MRV | https://ri.mrv.com.br/ |
| Cury | https://ri.cury.net/informacoes-aos-investidores/central-de-resultados/ |
| Tenda | https://ri.tenda.com/informacoes-financeiras/central-de-resultados |
| Plano&Plano | https://ri.planoeplano.com.br/ |
| Direcional | https://ri.direcional.com.br/ |
| Pacaembu | https://ri.pacaembu.com/ |

Alguns portais carregam arquivos via JavaScript. O script `scrape_once.py` mostra quando o HTML estatico nao traz links candidatos; nesses casos o fallback previsto e Selenium ou atualizacao da URL da central.

API em desenvolvimento:

```bash
uvicorn api.app:app --reload --port 8000
```

Painel visual:

```text
http://127.0.0.1:8000/
```

O painel permite buscar links de PDFs nos portais RI, processar PDFs pelo Gemini e abrir os PDFs salvos localmente.
Os PDFs baixados/processados ficam em:

```text
data/pdfs/
```

Pipeline com scheduler diario:

```bash
python main.py
```

Processar um PDF local:

```bash
python scripts/process_local_pdf.py ..\exemplo_Boletim_Conjuntura_2025_3T.pdf --empresa Consolidado --ano 2025 --trimestre 3
```

Rodar webscraping imediatamente nos portais RI configurados:

```bash
python scripts/scrape_once.py --max-links 3
```

Processar PDFs novos encontrados no RI:

```bash
python scripts/scrape_once.py --processar --max-links 1
```

Filtrar uma empresa:

```bash
python scripts/scrape_once.py --empresa MRV --max-links 5
```

O scheduler continuo fica em `python main.py` e faz a varredura diaria as 08:00.

## Aderencia aos requisitos

| Requisito do desafio | Implementacao |
|---|---|
| Coleta automatizada em RI | `scraper/ri_scraper.py`, `scraper/companies.py`, `scraper/scheduler.py`, `scripts/scrape_once.py` e painel web |
| Gatilho continuo | `APScheduler` em `main.py`, varredura diaria as 08:00 |
| Idempotencia | SHA-256 do PDF e verificacao em `catalog.pdf_catalog` antes de reprocessar |
| Parsing/chunking | `processing/pdf_reader.py` com PyMuPDF e `processing/chunker.py` com filtro semantico |
| Extracao semantica com LLM | `processing/llm_extractor.py` usando Gemini + JSON Schema |
| Contrato semantico | `processing/validator.py` com Pydantic v2 e normalizacao de empresa/periodo/metricas |
| Catalogo e linhagem | SQLite + SQLAlchemy em `catalog/models.py` e `catalog/catalog_db.py`; tabela `data_lineage` registra PDF, hash, paginas, modelo e prompt |
| API REST/JSON | FastAPI em `api/`, com filtros por empresa, ano e trimestre |
| Valores absolutos | Prompt orienta ignorar percentuais de variacao e retornar `null` quando ausente |
| Resiliencia de layout | Processa PDFs textuais/tabelas/slides por chunks; fallback previsto para OCR/imagem |

Endpoints principais:

- `GET /api/conjuntura`
- `GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3`
- `GET /api/conjuntura/empresas`
- `GET /api/conjuntura/periodos`
- `POST /api/scraping/descobrir?empresa=MRV&max_links=1`
- `POST /api/scraping/processar?empresa=MRV&max_links=1`
- `GET /api/pdfs`
- `GET /api/pdfs/by-hash/{hash}`
- `GET /api/pipeline/status`
- `GET /api/health`
