# Checklist pre-PR - Projeto Individual 4

## Status geral

O projeto atende ao escopo principal do desafio: implementa um pipeline UDA para coletar PDFs de previas operacionais em portais RI, extrair metricas com LLM, validar com contrato semantico, registrar catalogo/linhagem e servir os dados por API REST.

## Aderencia aos requisitos do professor

| Requisito | Status | Evidencia |
|---|---:|---|
| Coleta em portais RI/Central de Resultados | OK | `scraper/companies.py`, `scraper/ri_scraper.py` |
| Observacao continua/agendada | OK | `scraper/scheduler.py`, `main.py` com APScheduler |
| Idempotencia por hash | OK | SHA-256 em `scraper/ri_scraper.py`; `is_hash_known()` em `catalog/catalog_db.py` |
| Parsing de PDF | OK | `processing/pdf_reader.py` com PyMuPDF |
| Chunking semantico | OK | `processing/chunker.py` |
| Extracao semantica por LLM | OK | `processing/llm_extractor.py` com Gemini |
| Contrato semantico e validacao | OK | `processing/validator.py` com Pydantic v2 |
| Valores ausentes como NULL | OK | Prompt + Pydantic aceitam `None` |
| Ignorar percentuais de variacao | OK | Regras no `SYSTEM_PROMPT` |
| Catalogo de dados | OK | SQLite + SQLAlchemy |
| Linhagem de dados | OK | Tabela `data_lineage` registra PDF, hash, URL, paginas e modelo |
| API REST com filtros | OK | `GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3` |
| Frontend | Extra | HTML/CSS/JS puro para demonstracao |

## Riscos conhecidos

- Cury e Plano&Plano podem exigir Selenium/API interna, pois alguns links nao aparecem no HTML estatico.
- Gemini pode retornar `503` por alta demanda; o projeto trata isso e tenta fallback para `gemini-2.5-flash-lite`.
- A extracao depende da qualidade do texto extraido do PDF; OCR/imagem esta previsto, mas nao e o foco principal dos testes unitarios.
- A interface grafica nao e criterio central de avaliacao, mas ajuda na demonstracao.

## Comandos validados

```powershell
python -m compileall api catalog processing scraper scripts tests main.py
python -m unittest discover -s tests
python -m pip install -r requirements.txt --dry-run
```

Endpoints testados com `TestClient`:

```text
GET /api/health
GET /api/conjuntura
GET /api/pipeline/resumo
GET /api/pdfs
GET /
```

## Nao commitar

Estes itens estao ignorados por `.gitignore` e nao devem entrar no PR:

```text
.env
venv/
__pycache__/
data/*.db
data/*.log
data/*.jsonl
data/pdfs/
data/images/
```

## Sugestao de descricao para o Pull Request

Implementa pipeline UDA para o Projeto Individual 4, com scraping de portais RI, deduplicacao por SHA-256, processamento de PDFs com PyMuPDF/chunking semantico, extracao com Gemini, validacao Pydantic, catalogo SQLite com linhagem, API FastAPI e dashboard web para demonstracao.
