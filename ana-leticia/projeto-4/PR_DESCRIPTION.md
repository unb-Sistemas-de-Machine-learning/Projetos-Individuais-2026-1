# PR: Adicionar Pipeline UDA para Relatório de Conjuntura do Setor Habitacional

## Contexto

O Ministério das Cidades precisa de um conjunto de dados operacional consolidado a partir dos relatórios trimestrais das principais construtoras. Esses relatórios são publicados em PDF nos portais de Relações com Investidores (RI) de cada empresa, mas não estão disponíveis em um formato estruturado e consultável.

Este pipeline automatiza todo o ciclo: **descoberta → extração → validação → API**.

## O que foi feito

* **crawler.py**: Scraper baseado em polling para 6 portais de RI (MRV, Cury, Tenda, Direcional, Plano & Plano e Pacaembu), com filtragem por palavras-chave e inferência de período.
* **extractor.py**: Motor de processamento de PDFs com duas estratégias:

  * **Semantic Chunking** (padrão): pontua páginas pela densidade de palavras-chave operacionais.
  * **Full-Scan**: utilizado para documentos curtos (até 30 páginas).
* **models.py**: Contrato semântico utilizando Pydantic v2, com validadores que:

  * rejeitam percentuais de variação;
  * normalizam separadores monetários brasileiros;
  * garantem segurança contra valores nulos.
* **database.py**: Camada SQLite com verificação de idempotência via SHA-256 e rastreabilidade completa dos dados (cada registro operacional mantém vínculo com a URL do PDF de origem).
* **scheduler.py**: Job agendado com APScheduler (execução diária às 07:00 UTC), responsável por orquestrar o fluxo:
  **rastreamento → verificação de hash → extração via LLM → persistência**.
* **main.py**: API FastAPI com:

  * `GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3T25`
  * endpoints de catálogo/rastreabilidade
  * endpoints administrativos para execuções manuais do pipeline.

## Como testar

```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Configurar chave da API
export ANTHROPIC_API_KEY="sk-ant-..."

# 3. Iniciar aplicação
uvicorn main:app --reload --port 8000

# 4. Acionar pipeline manualmente
curl -X POST http://localhost:8000/api/pipeline/trigger

# 5. Processar um PDF específico para testes
curl -X POST "http://localhost:8000/api/pipeline/ingest-url?url=URL_DO_PDF&empresa=MRV&ano=2025&trimestre=3T25"

# 6. Consultar resultados
curl "http://localhost:8000/api/conjuntura?empresa=MRV&ano=2025&trimestre=3T25"

# 7. Verificar rastreabilidade
curl "http://localhost:8000/api/catalogo?empresa=MRV"
```

## Decisões de arquitetura

* **Polling em vez de Webhooks**: os portais de RI não disponibilizam RSS ou webhooks. Uma verificação diária às 07:00 UTC cobre adequadamente a periodicidade trimestral das publicações sem sobrecarregar os servidores.
* **Semantic Chunking**: cada página do PDF recebe uma pontuação baseada na densidade de palavras-chave operacionais, enviando apenas as páginas mais relevantes para a LLM. Isso reduz em aproximadamente **70%** o custo com tokens em apresentações e relatórios extensos.
* **Pydantic como segunda camada de defesa**: os validadores rejeitam valores percentuais que tentem se passar por valores absolutos, convertem formatos brasileiros como `1.234.567` para `1234567.0` e realizam coerção segura de inteiros.
* **Idempotência via SHA-256**: o hash é verificado antes de qualquer chamada à LLM. PDFs já processados são ignorados silenciosamente, evitando registros duplicados no banco e custos desnecessários de API.
* **SQLite com chave de rastreabilidade (lineage FK)**: cada registro em `operational_data` aponta para `document_catalog`, que armazena a URL exata de origem e o hash do arquivo, garantindo trilha completa de auditoria.

## Impacto

* Afeta apenas novos arquivos no diretório `projeto-4/`; não há alterações em outras entregas.
* Requer a variável de ambiente `ANTHROPIC_API_KEY` em tempo de execução.
* O banco SQLite (`uda_pipeline.db`) é criado automaticamente na primeira execução, no diretório de trabalho.

## Evidências

* `GET /api/conjuntura` retorna JSON estruturado contendo todas as métricas operacionais.
* `GET /api/catalogo` exibe a rastreabilidade dos documentos, incluindo hashes SHA-256 e URLs de origem.
* `GET /api/pipeline/status` apresenta o estado do agendador e os logs das últimas cinco execuções.
* As validações do Pydantic impedem que saídas malformadas da LLM sejam gravadas no banco de dados, registrando o erro em log.
