# Prompt para gerar slides no Gemini

Use este arquivo como briefing para pedir ao Gemini que gere uma apresentacao em Google Slides sobre o projeto.

## Prompt sugerido

Crie uma apresentacao de 8 a 10 slides, em portugues do Brasil, para apresentar um projeto universitario chamado **Pipeline UDA - Setor Habitacional**.

O publico e formado por professor e colegas de disciplina de Sistemas de Machine Learning. A apresentacao deve ser objetiva, tecnica e visual, mostrando problema, arquitetura, fluxo de dados, validacao e demonstracao.

Use um estilo visual profissional de dashboard/governo/dados: fundo claro, azul/verde discretos, cards simples, diagramas de fluxo e icones de banco de dados, PDF, API, robo/IA e dashboard.

## Contexto do desafio

O projeto resolve um problema de **Analise de Dados Nao Estruturados (UDA)**: transformar PDFs trimestrais publicados nos portais de Relacoes com Investidores de incorporadoras brasileiras em dados estruturados para alimentar um boletim de conjuntura habitacional.

As empresas monitoradas sao:

- MRV
- Cury
- Tenda
- Plano&Plano
- Direcional
- Pacaembu

O pipeline coleta PDFs de previas operacionais nos portais RI, processa o texto com chunking semantico, usa Gemini para extrair metricas, valida os dados com Pydantic, salva em SQLite com linhagem e disponibiliza tudo por FastAPI e um painel web.

## Arquitetura implementada

Camadas:

1. **Extracao automatizada**
   - Scraping com `requests` e `BeautifulSoup`
   - Fontes em `scraper/companies.py`
   - Scheduler diario com `APScheduler`
   - Deduplicacao por SHA-256

2. **Processamento UDA**
   - Leitura de PDF com PyMuPDF
   - Chunking semantico por palavras-chave operacionais
   - Extracao com Gemini (`google-genai`)
   - Saida estruturada por JSON Schema
   - Fallback para `gemini-2.5-flash-lite`

3. **Contrato, catalogo e API**
   - Validacao Pydantic v2
   - SQLite + SQLAlchemy
   - Tabelas para dados operacionais, catalogo de PDFs e linhagem
   - FastAPI com filtros por empresa, ano e trimestre
   - Frontend HTML/CSS/JS puro

## Metricas extraidas

- Empresa
- Ano
- Trimestre
- Lancamentos em unidades
- Lancamentos em VGV R$ milhoes
- Vendas em unidades
- Vendas em VGV R$ milhoes
- VSO percentual
- Estoque em unidades
- Fonte PDF URL
- Fonte PDF hash
- Data de extracao

## Regras do contrato semantico

O prompt e o schema orientam o LLM a:

- Extrair apenas valores absolutos
- Ignorar percentuais de variacao de marketing, como `+32%`
- Converter VGV para R$ milhoes
- Retornar `null` quando um campo nao existir
- Nunca inventar valores
- Responder apenas JSON aderente ao schema

## Endpoints da API

Inclua em um slide:

```text
GET  /api/conjuntura
GET  /api/conjuntura?empresa=MRV&ano=2025&trimestre=3
GET  /api/conjuntura/empresas
GET  /api/conjuntura/periodos
GET  /api/pipeline/status
GET  /api/pipeline/resumo
GET  /api/pdfs
POST /api/scraping/descobrir
POST /api/scraping/processar
```

## Frontend

O painel web permite:

- Visualizar KPIs do catalogo
- Buscar links de PDFs nos portais RI
- Processar PDFs pela interface
- Listar PDFs salvos
- Abrir PDFs pelo navegador
- Ver status do pipeline
- Filtrar dados por empresa, periodo e trimestre
- Ver grafico em canvas

## Roteiro dos slides

1. **Titulo**
   - Pipeline UDA - Setor Habitacional
   - De PDFs de RI a dados estruturados com IA

2. **Problema**
   - Dados habitacionais estao em PDFs trimestrais espalhados nos portais RI
   - Layouts variam entre empresas e trimestres
   - O boletim precisa de dados estruturados e auditaveis

3. **Objetivo**
   - Automatizar coleta, extracao, validacao, catalogacao e servico dos dados

4. **Arquitetura em 3 camadas**
   - Scraping/scheduler
   - Processamento UDA com Gemini
   - Catalogo/API/frontend

5. **Fluxo de dados**
   - Portal RI -> PDF -> SHA-256 -> cache -> PyMuPDF -> chunks -> Gemini -> Pydantic -> SQLite -> API -> Dashboard

6. **Contrato semantico**
   - Regras de extracao
   - JSON Schema
   - Pydantic
   - Protecao contra alucinacao

7. **Catalogo e linhagem**
   - `pdf_catalog`
   - `dados_operacionais`
   - `data_lineage`
   - Auditoria por URL, hash, paginas e modelo LLM

8. **API e Dashboard**
   - Mostrar endpoints
   - Mostrar filtros e indicadores
   - Explicar que o frontend e apoio visual, mas a avaliacao principal e a arquitetura

9. **Resultados e validacao**
   - Testes unitarios
   - Processamento local de PDF de exemplo
   - Scraping de portais RI
   - Tratamento de falhas como quota/503 do Gemini

10. **Conclusao**
    - Pipeline resiliente contra variacao de layout
    - Idempotente e auditavel
    - Pronto para alimentar relatorios de conjuntura
    - Proximos passos: Selenium para portais JS, mais testes com layouts e deploy

## Observacoes importantes para o apresentador

- Destacar que a interface grafica nao era requisito principal, mas foi adicionada para facilitar demonstracao.
- Destacar que a idempotencia evita custo desnecessario com LLM.
- Destacar que os PDFs salvos ficam em `data/pdfs/`, mas essa pasta nao deve ser commitada.
- Explicar que alguns portais carregam links via JavaScript; o fallback previsto e Selenium.
- Explicar que falhas `503` do Gemini sao externas e o projeto possui fallback para modelo lite.

## Texto curto para abrir a apresentacao

Este projeto implementa um pipeline de UDA para o setor habitacional. A solucao monitora portais de RI, baixa previas operacionais em PDF, aplica parsing e chunking semantico, usa Gemini para extrair dados absolutos, valida o resultado com um contrato Pydantic, registra linhagem em SQLite e disponibiliza os dados via API REST e dashboard web.
