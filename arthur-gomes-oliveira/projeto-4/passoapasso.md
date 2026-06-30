# Pipeline UDA — Setor Habitacional

Pipeline de Análise de Dados Não Estruturados (UDA) para extração automatizada de prévias operacionais de construtoras em PDF, processamento via LLM e exposição via API REST.

---

## Status do Projeto

- [x] Estrutura base do projeto criada
- [x] Módulo de scraping/polling dos portais de RI
- [x] Hash de idempotência (SHA-256)
- [x] Parser de PDF (PyMuPDF)
- [x] Integração com LLM (Claude API)
- [x] Contrato Semântico (Pydantic)
- [x] Banco de dados + linhagem dos dados
- [x] API REST (FastAPI)
- [x] Testes com 2 layouts diferentes
- [x] Docker / instruções de execução

---

## Arquitetura Geral

```
[Sites de RI das Construtoras]
          |
          v
[Scheduler/Poller] -- verifica URLs periodicamente
          |
          v
[Deduplicador] -- calcula SHA-256 do PDF; ignora se já processado
          |
          v
[Parser de PDF] -- extrai texto via PyMuPDF
          |
          v
[Motor LLM (Claude API)] -- extrai dados estruturados com Pydantic
          |
          v
[Banco de Dados SQLite/PostgreSQL] -- salva dados + linhagem
          |
          v
[API REST (FastAPI)] -- serve os dados via endpoints
```

---

## Justificativa da Abordagem de Extração (vs. Alternativas da Literatura)

A spec exige escolha justificada entre frameworks declarativos e solução nativa. Comparação:

| Abordagem | Ferramenta | Por que não escolhemos |
|---|---|---|
| Framework declarativo | **LOTUS** | Operadores `sem_extract`/`sem_filter` são poderosos, mas dependem de um modelo de dados vetorial (embeddings + índice). Para PDFs curtos de RI sem necessidade de RAG, o overhead de indexar cada documento supera o benefício. |
| Framework declarativo | **DocETL** | Pipelines multi-agente são ideais para documentos longos e heterogêneos. Para prévias operacionais (5-20 páginas com estrutura repetível por trimestre), adiciona complexidade desnecessária. |
| Framework declarativo | **Palimpzest** | Ainda em pesquisa acadêmica, sem suporte de produção estável. Risco alto para um projeto com prazo definido. |
| **Solução nativa** | **PyMuPDF + Claude API** | **Escolhida.** Controle total do fluxo, sem dependências externas frágeis. PyMuPDF extrai texto por página em milissegundos; Claude com saída estruturada (Pydantic) garante o contrato semântico. Resiliência a layouts vem do LLM, não de regras do framework. |

---

## Stack Tecnológica

| Componente | Biblioteca/Ferramenta | Justificativa |
|---|---|---|
| PDF Parsing | `PyMuPDF (fitz)` | Rápido, leve, extrai texto e tabelas sem coordenadas fixas |
| LLM | `Claude API (claude-sonnet-4-6)` | Melhor custo-benefício para extração estruturada |
| Contrato Semântico | `Pydantic v2` | Validação forte de tipos, integra bem com Claude |
| Scheduler | `APScheduler` | Simples de configurar para polling periódico |
| API | `FastAPI` | Rápido de implementar, documentação automática |
| Banco de Dados | `SQLite` (dev) / `PostgreSQL` (prod) | SQLite para simplicidade inicial |
| ORM | `SQLAlchemy` | Abstrai o banco, fácil migrar de SQLite para Postgres |
| HTTP Client | `httpx` | Async, moderno, melhor que requests |
| Variáveis de Ambiente | `python-dotenv` | Gerenciar chave da API |

---

## Estrutura de Arquivos

```
projeto-4/
├── README.md                   # Este arquivo
├── .env.example                # Variáveis de ambiente necessárias
├── requirements.txt            # Dependências Python
├── docker-compose.yml          # (opcional) Para rodar tudo junto
│
├── app/
│   ├── __init__.py
│   ├── main.py                 # Entrypoint FastAPI
│   ├── config.py               # Configurações e variáveis de ambiente
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py           # Endpoints REST
│   │
│   ├── scraper/
│   │   ├── __init__.py
│   │   ├── scheduler.py        # APScheduler — dispara o polling
│   │   ├── poller.py           # Lógica de varredura dos sites de RI
│   │   └── sources.py          # URLs e configurações de cada construtora
│   │
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── deduplicator.py     # Hash SHA-256 + verificação no banco
│   │   ├── pdf_parser.py       # Extração de texto via PyMuPDF
│   │   ├── llm_extractor.py    # Chamada ao Claude API
│   │   └── contracts.py        # Modelos Pydantic (contrato semântico)
│   │
│   └── database/
│       ├── __init__.py
│       ├── models.py           # Modelos SQLAlchemy
│       ├── session.py          # Configuração da sessão do banco
│       └── crud.py             # Operações de leitura/escrita
│
└── tests/
    ├── test_pdf_parser.py
    ├── test_llm_extractor.py
    └── test_api.py
```

---

## Variáveis de Ambiente (.env)

```env
ANTHROPIC_API_KEY=sk-ant-...       # Chave da Claude API
DATABASE_URL=sqlite:///./uda.db    # URL do banco de dados
POLLING_INTERVAL_HOURS=24          # Intervalo de verificação dos sites de RI
LOG_LEVEL=INFO
```

---

## Modelos de Dados

### Contrato Semântico (Pydantic) — `app/pipeline/contracts.py`

```python
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum

class Trimestre(str, Enum):
    T1 = "1T"
    T2 = "2T"
    T3 = "3T"
    T4 = "4T"

class PreviewOperacional(BaseModel):
    empresa: str = Field(description="Nome da construtora")
    ano: int = Field(description="Ano de referência do relatório")
    trimestre: Trimestre = Field(description="Trimestre de referência")

    # Métricas de vendas (valores absolutos, nunca percentuais)
    vendas_contratadas: Optional[float] = Field(None, description="Vendas contratadas brutas em R$ mil. NULL se não encontrado.")
    unidades_vendidas: Optional[int] = Field(None, description="Número absoluto de unidades vendidas no período. NULL se não encontrado.")
    vso: Optional[float] = Field(None, description="Velocidade sobre oferta em percentual. NULL se não encontrado.")

    # Métricas de lançamentos
    lancamentos_valor: Optional[float] = Field(None, description="Valor total de lançamentos em R$ mil. NULL se não encontrado.")
    unidades_lancadas: Optional[int] = Field(None, description="Número de unidades lançadas. NULL se não encontrado.")

    # Métricas operacionais
    estoque_valor: Optional[float] = Field(None, description="Valor do estoque a valor de mercado em R$ mil. NULL se não encontrado.")
    unidades_estoque: Optional[int] = Field(None, description="Número de unidades em estoque. NULL se não encontrado.")

    # Linhagem
    fonte_url: str = Field(description="URL do PDF original de onde os dados foram extraídos")
    data_coleta: str = Field(description="Data/hora da coleta no formato ISO 8601")
    hash_documento: str = Field(description="SHA-256 do arquivo PDF para rastreabilidade")
```

### Modelo do Banco — `app/database/models.py`

```python
# Tabela principal de dados extraídos
class DadoOperacional(Base):
    id, empresa, ano, trimestre
    vendas_contratadas, unidades_vendidas, vso
    lancamentos_valor, unidades_lancadas
    estoque_valor, unidades_estoque
    fonte_url, data_coleta, hash_documento  # linhagem

# Catálogo de documentos processados (para idempotência e rastreabilidade de erros)
class DocumentoCatalogo(Base):
    id, hash_documento, url, empresa
    data_processamento
    status          # "processado" | "duplicado" | "erro_validacao" | "erro_llm"
    erro_detalhe    # JSON bruto retornado pelo LLM quando status="erro_validacao"
```

---

## Contrato Semântico como Filtro de Revisão e Qualidade

O contrato semântico não é apenas um modelo de dados — é o **filtro ativo de qualidade** do pipeline. O fluxo de validação funciona assim:

```
LLM retorna JSON
      |
      v
Pydantic valida o JSON
      |
   [válido?]
   /        \
 sim         não
  |           |
Salva em     Salva no catálogo com status="erro_validacao"
DadoOperacional  + registra o trecho JSON inválido no campo `erro_detalhe`
                 + NÃO salva em DadoOperacional (protege o banco)
                 + loga para revisão manual
```

**Regras de aceite/rejeição:**
- Se `empresa`, `ano` ou `trimestre` forem nulos → rejeita (campos obrigatórios, não há linhagem sem eles)
- Se todos os campos de métricas forem NULL → rejeita (extração vazia, provável falha de parsing da página)
- Se valor monetário for negativo → rejeita (invariante de negócio: vendas/estoque não podem ser negativos)
- Demais campos NULL são aceitos (dado ausente é diferente de dado inválido)

Esse comportamento transforma o Pydantic de schema passivo em barreira ativa que impede alucinações de contaminar o banco.

---

## Prompt do Sistema (LLM) — Contrato Semântico

O prompt deve ser blindado para evitar alucinações:

```
Você é um extrator especializado de dados financeiros/operacionais do setor habitacional brasileiro.

REGRAS OBRIGATÓRIAS:
1. Extraia APENAS valores absolutos (R$ mil, número de unidades). NUNCA retorne percentuais de variação (ex: "+15%", "cresceu 20%") como valor principal.
2. Se um dado não estiver explicitamente no documento, retorne NULL. NUNCA invente ou estime valores.
3. Valores monetários devem estar em R$ mil (divida por 1000 se estiver em R$ ou multiplique por 1000 se estiver em R$ bilhões).
4. Ignore métricas de marketing e variações percentuais destacadas pelo RI. Foque nas tabelas de dados operacionais.
5. O campo trimestre deve ser extraído do período de referência do documento, não da data de publicação.

Retorne os dados estritamente no formato JSON especificado. Não adicione campos extras.
```

---

## Endpoints da API

### `GET /api/conjuntura`
Retorna dados filtrados por empresa, ano e trimestre.

**Query params:**
- `empresa` (string, opcional) — ex: `MRV`, `Direcional`, `Cury`
- `ano` (int, opcional) — ex: `2025`
- `trimestre` (string, opcional) — ex: `3T`, `1T`
- `page` (int, default=1)
- `limit` (int, default=20)

**Exemplo:** `GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3T`

**Resposta:**
```json
{
  "total": 1,
  "dados": [
    {
      "empresa": "MRV",
      "ano": 2025,
      "trimestre": "3T",
      "vendas_contratadas": 2100000.0,
      "unidades_vendidas": 8500,
      "lancamentos_valor": 1800000.0,
      "estoque_valor": 950000.0,
      "fonte_url": "https://ri.mrv.com.br/...",
      "data_coleta": "2026-06-29T10:00:00Z",
      "hash_documento": "sha256:abc123..."
    }
  ]
}
```

### `GET /api/conjuntura/{id}`
Retorna um registro específico com linhagem completa.

### `GET /api/catalogo`
Lista todos os documentos já processados (catálogo de linhagem).

### `POST /api/processar`
Processa um PDF manualmente via URL (útil para testes).

**Body:**
```json
{
  "url": "https://ri.empresa.com.br/relatorio.pdf",
  "empresa": "MRV"
}
```

### `GET /health`
Health check da API.

---

## Fontes de Dados (Portais de RI)

| Empresa | URL do Portal de RI | Seção a monitorar |
|---|---|---|
| MRV | https://ri.mrv.com.br | Central de Resultados |
| Direcional | https://ri.direcional.com.br | Divulgação de Resultados |
| Cury | https://ri.cury.com.br | Central de Resultados |
| Plano & Plano | (buscar via Google "Plano e Plano RI") | Central de Resultados |
| Tenda | https://ri.construtora-tenda.com.br | Resultados |

> Estratégia: polling diário via APScheduler. Cada fonte tem um parser de links específico em `sources.py`.

---

## Estratégia de Chunking

Para este projeto, foi escolhida a **estratégia Full-Scan por página**:

- PDFs de prévias operacionais costumam ter entre 5-20 páginas
- Enviamos página por página ao LLM
- O LLM identifica quais páginas contêm tabelas operacionais
- Custo controlado: filtramos páginas sem dados numéricos antes de enviar (heurística: página com menos de 3 dígitos no texto é ignorada)

**Justificativa:** Os PDFs de RI são relativamente curtos e o layout varia muito entre empresas. Chunking semântico exigiria heurísticas específicas por empresa, quebrando a resiliência. O full-scan por página mantém a robustez a variações de layout.

---

## Validação com Dois Layouts Diferentes (Critério Obrigatório)

A spec exige que o pipeline funcione com **pelo menos dois layouts distintos**. Os dois casos de teste são:

### Layout 1 — Boletim de Conjuntura (formato tabular institucional)
- **Arquivo:** `exemplo_Boletim_Conjuntura_2025_3T.pdf` (disponível no repo)
- **Características:** tabelas com bordas, células nomeadas, estrutura regular
- **Empresa de referência:** consolidado de múltiplas construtoras
- **Desafio:** identificar a construtora correta por linha da tabela

### Layout 2 — Prévia Operacional MRV (formato apresentação de slides)
- **URL de coleta:** portal RI da MRV → Central de Resultados → Prévia 1T26
- **Características:** slides com gráficos, métricas em destaque visual, sem tabela estruturada
- **Empresa:** MRV Engenharia
- **Desafio:** extrair valores absolutos ignorando os percentuais de variação destacados pelo marketing

**Evidência de resiliência:** ambos os PDFs serão processados pelo mesmo `llm_extractor.py` sem nenhuma adaptação de código por empresa. Os resultados de ambas as extrações serão salvos no banco e consultáveis via API.

---

## Como Executar

### 1. Instalar dependências
```bash
cd projeto-4
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configurar variáveis de ambiente
```bash
cp .env.example .env
# Editar .env com sua ANTHROPIC_API_KEY
```

### 3. Inicializar o banco de dados
```bash
python -m app.database.session  # Cria as tabelas
```

### 4. Rodar a API
```bash
uvicorn app.main:app --reload --port 8000
```

### 5. Testar com um PDF manualmente
```bash
curl -X POST http://localhost:8000/api/processar \
  -H "Content-Type: application/json" \
  -d '{"url": "https://github.com/.../exemplo_Boletim_Conjuntura_2025_3T.pdf", "empresa": "Boletim"}'
```

### 6. Consultar dados extraídos
```bash
curl "http://localhost:8000/api/conjuntura?ano=2025&trimestre=3T"
```

### 7. Rodar o scheduler (polling automático)
```bash
python -m app.scraper.scheduler
```

---

## Ordem de Implementação (2 dias)

### Dia 1 — Pipeline de extração funcionando

1. `requirements.txt` + `.env.example`
2. `app/database/models.py` + `app/database/session.py`
3. `app/pipeline/contracts.py` (Pydantic)
4. `app/pipeline/pdf_parser.py` (PyMuPDF)
5. `app/pipeline/llm_extractor.py` (Claude API)
6. `app/pipeline/deduplicator.py` (SHA-256)
7. Testar pipeline completo com o PDF de exemplo (`exemplo_Boletim_Conjuntura_2025_3T.pdf`)

### Dia 2 — API + Scraper + Testes

1. `app/database/crud.py`
2. `app/api/routes.py` (FastAPI)
3. `app/main.py`
4. `app/scraper/sources.py` + `app/scraper/poller.py`
5. `app/scraper/scheduler.py`
6. Testar com PDF de 2ª empresa (layout diferente)
7. Ajustar prompts se necessário
8. Documentar no README final

---

## Dependências (requirements.txt)

```
fastapi==0.115.0
uvicorn[standard]==0.30.0
sqlalchemy==2.0.36
pydantic==2.9.0
anthropic==0.40.0
PyMuPDF==1.24.14
httpx==0.27.2
apscheduler==3.10.4
python-dotenv==1.0.1
aiofiles==24.1.0
```

---

## Critérios de Avaliação e Como Atendemos

| Critério | Como atendemos |
|---|---|
| Qualidade do Contrato Semântico | Pydantic v2 + prompt blindado com regras explícitas |
| Resiliência a variações de layout | Full-scan por página: não depende de coordenadas fixas |
| Extração de valores absolutos | Prompt proíbe explicitamente retornar percentuais |
| Modelagem temporal e API | Campos `ano` + `trimestre` normalizados, API com filtros |
| Idempotência | SHA-256 do PDF verificado antes de qualquer chamada ao LLM |
| Linhagem dos dados | `fonte_url` + `hash_documento` + `data_coleta` em cada registro |
