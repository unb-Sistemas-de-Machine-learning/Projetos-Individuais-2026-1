# UDA Pipeline - Setor Habitacional

**Identificação:** Letícia Resende da Silva - 211031118

Pipeline para coletar previas operacionais em PDF de portais de RI, extrair metricas absolutas com LLM e servir os dados por API REST para relatorios de conjuntura.

## Arquitetura

O projeto possui as tres camadas exigidas pelo desafio:

- **Extracao automatizada**: scheduler com polling diario, descoberta de PDFs em centrais de RI e processamento automatico de novos documentos.
- **Contrato semantico**: prompt + JSON Schema/Pydantic para forcar saida estruturada, tratar ausencias como `null`, registrar evidencia e ignorar percentuais de variacao.
- **Catalogo e linhagem**: SQLite com hash unico do documento, URL original, texto extraido, metricas, evidencia e log de descoberta.

## Fontes monitoradas

Por padrao, o pipeline monitora centrais de RI de:

- MRV
- Direcional
- Tenda
- Cury
- Pacaembu

As fontes podem ser sobrescritas por `UDA_RI_SOURCES_JSON`:

```json
[
  {"company": "MRV", "listing_url": "https://ri.mrv.com.br/informacoes-financeiras/central-de-resultados/"}
]
```

## Como executar

```powershell
python -m pip install -e .[dev]
$env:OPENAI_API_KEY="sua-chave"
uvicorn uda_pipeline.main:app --reload
```

Sem `OPENAI_API_KEY`, o coletor baixa, cataloga e extrai texto dos PDFs, mas deixa a extracao semantica pendente.

## Variaveis de ambiente

- `OPENAI_API_KEY`: habilita a extracao semantica com LLM.
- `UDA_LLM_MODEL`: modelo usado pelo cliente OpenAI. Padrao: `gpt-4o-mini`.
- `UDA_POLL_INTERVAL_MINUTES`: intervalo do polling. Minimo: 15. Padrao: 1440.
- `UDA_MAX_PDFS_PER_SOURCE`: limite de PDFs processados por fonte a cada ciclo. Padrao: 5.
- `UDA_DATABASE_PATH`: caminho do SQLite. Padrao: `data/catalog.db`.
- `UDA_RAW_PDF_DIR`: diretorio de PDFs baixados. Padrao: `data/raw_pdfs`.
- `UDA_RI_SOURCES_JSON`: lista JSON de fontes RI.

## Endpoints

- `GET /health`
- `GET /api/sources`
- `GET /api/documents`
- `GET /api/documents/{document_hash}`
- `POST /api/documents`
- `POST /api/documents/{document_hash}/extract`
- `POST /api/collector/run`
- `GET /api/collector/logs`
- `GET /api/conjuntura?empresa=MRV&ano=2026&trimestre=1`

## Estrategia de idempotencia

Antes do download, o coletor verifica se a URL ja foi catalogada. Depois do download, calcula SHA-256 combinando URL e bytes do PDF para evitar reprocessamento do mesmo arquivo. Se o hash ja existir, o documento e ignorado antes de acionar o LLM.

## Estrategia UDA

O PDF e lido com PyMuPDF e cada pagina fica marcada no texto (`[PAGE n]`). O texto passa por chunking priorizado por termos de metricas operacionais/financeiras, reduzindo custo de tokens e mantendo o foco em tabelas e secoes relevantes.

O contrato semantico pede apenas valores absolutos como VGV, unidades vendidas, lancamentos, estoque, distratos, entregas e repasses. Percentuais de variacao, crescimento, queda, YoY/QoQ/T/T/A/A sao descartados antes de salvar.

## Validacao local

```powershell
python -m pytest -q -p no:cacheprovider
python -m ruff check .
python -m mypy src
```
