# Relatório de Entrega — Projeto 4: Pipeline de UDA para o Setor Habitacional

| Campo | Valor |
|---|---|
| **Aluno** | Marco Marques de Castro |
| **Matrícula** | 211062197 |
| **Disciplina** | GCES — Gerência de Configuração e Evolução de Software |
| **Data de Entrega** | 08/06/2026 |
| **Repositório** | Projetos-Individuais-2026-1 — branch `projeto-individual-4/marco-marques` |

---

## 1. Problema e Contexto

O Ministério das Cidades produz periodicamente o **Boletim de Conjuntura do Setor Habitacional**, que consolida métricas operacionais das principais incorporadoras brasileiras: MRV, Cury, Tenda, Plano & Plano, Direcional e Pacaembu.

Essas métricas estão fragmentadas em PDFs de **prévias operacionais** publicados trimestralmente nos portais de Relações com Investidores (RI) de cada empresa. O desafio central é duplo:

1. **Volume e dispersão:** cada empresa publica em seu próprio portal, com layouts distintos e sem padronização
2. **Viés de apresentação:** os relatórios de RI tendem a destacar variações percentuais favoráveis (ex: "+14% em lançamentos vs. 2T25") em vez dos valores absolutos brutos — que são o que o boletim governamental precisa para calcular históricos reais

O boletim de referência fornecido (3T25) confirma isso: contém apenas variações percentuais entre períodos, não os VGVs em R$ milhões nem as contagens absolutas de unidades.

A solução implementada é um **Pipeline de Análise de Dados Não Estruturados (UDA)** que:
- Monitora continuamente os portais de RI
- Extrai valores absolutos via LLM (agnóstico ao layout)
- Armazena com linhagem completa (rastreabilidade até o PDF fonte)
- Serve os dados por uma API REST consultável

---

## 2. Arquitetura Geral

```
┌──────────────────────────────────────────────────────────────────────────┐
│  CAMADA A — Extração Automatizada (Orientada a Eventos)                  │
│                                                                          │
│  APScheduler ──► CronJob 08:00 BRT ──► crawler.py                       │
│                                           │                              │
│                                  Scraping portais de RI                  │
│                                           │                              │
│                                  Encontra links de PDF                   │
│                                           │                              │
│                              Baixa conteúdo (bytes)                      │
│                                           │                              │
│                              SHA-256 do conteúdo                         │
│                                           │                              │
│                         catalog.ja_processado(hash)?                     │
│                              ┌────────────┤                              │
│                             Sim          Não                             │
│                              │            │                              │
│                           Ignora     Salva PDF                           │
│                                       Registra no catálogo               │
│                                       Dispara Camada B                   │
└──────────────────────────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  CAMADA B — Módulo UDA (Processamento Semântico)                         │
│                                                                          │
│  PyMuPDF lê o PDF                                                        │
│      │                                                                   │
│      ├── ≤ 5 páginas ──► Full-scan (texto integral)                      │
│      │                                                                   │
│      └── > 5 páginas ──► Chunking Semântico                              │
│                              Filtra páginas por keywords operacionais    │
│                              (vgv, lançamentos, vendas, estoque, vso...) │
│                              Concatena só as páginas relevantes          │
│                                                                          │
│  Texto ──► Claude Haiku ──► JSON bruto                                   │
│                                  │                                       │
│                         Pydantic valida contrato                         │
│                         (tipos, nulls, rejeita extras)                   │
│                                  │                                       │
│                         Injeta linhagem                                  │
│                         (url, sha256, timestamp)                         │
└──────────────────────────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  CAMADA C — Camada de Serviço (API REST)                                 │
│                                                                          │
│  GET  /api/conjuntura?empresa=MRV&ano=2025&trimestre=3                   │
│  GET  /api/empresas                                                      │
│  GET  /api/catalogo/documentos                                           │
│  POST /api/pipeline/processar         (URL → background)                 │
│  POST /api/pipeline/processar-local   (arquivo local → síncrono)         │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Camada A — Extração Automatizada e Contínua

### 3.1 Gatilho de Ingestão

**Estratégia escolhida: Polling com CronJob diário**

Implementado em `src/scheduler_daemon.py` usando a biblioteca `APScheduler`. O scheduler é iniciado como um daemon Python independente que:

1. Ao iniciar, executa uma varredura imediata (`varrer_todas()`)
2. Agenda varreduras diárias às **08:00 no fuso horário de Brasília (America/Sao_Paulo)**

```python
scheduler.add_job(
    varrer_todas,
    trigger=CronTrigger(hour=8, minute=0),
    id="varredura_diaria",
)
```

**Justificativa da escolha de polling sobre webhooks/RSS:**
- Nenhuma das incorporadoras monitoradas oferece RSS ou webhook público nas Centrais de Resultados
- Polling diário respeita os servidores das empresas (sem sobrecarga) e é suficiente para PDFs publicados trimestralmente
- Solução portável: funciona independentemente de infraestrutura externa

**Mecanismo de scraping (crawler.py):**
Para cada empresa configurada em `EMPRESAS`, o crawler:
1. Acessa a URL da Central de Resultados com `requests`
2. Extrai todos os links `href` que apontem para `.pdf`
3. Filtra pelos que contenham palavras-chave relevantes (prévia, operacional, resultado, trimestral)
4. Retorna a lista de URLs candidatas

### 3.2 Idempotência e Prevenção de Duplicidade

**O hash é calculado sobre o CONTEÚDO do arquivo (bytes), não sobre a URL nem o nome.**

Isso garante que:
- O mesmo PDF hospedado em URLs diferentes seja reconhecido como duplicata
- Arquivos renomeados não sejam reprocessados
- Apenas conteúdo genuinamente novo consuma tokens de API

Fluxo de deduplicação em `scheduler_daemon.py`:

```python
# 1. Baixa o conteúdo (stream)
conteudo = requests.get(url).content

# 2. Calcula SHA-256 do conteúdo
hash_doc = hashlib.sha256(conteudo).hexdigest()

# 3. Verifica no catálogo ANTES de qualquer processamento
if catalogo.ja_processado(hash_doc):
    return  # Ignora. Zero tokens consumidos.

# 4. Só então salva em disco e processa
```

A verificação no banco (`catalog.py`):
```sql
SELECT 1 FROM documentos WHERE hash_sha256 = ? AND status = 'processado'
```

---

## 4. Camada B — Módulo UDA (Processamento Semântico)

### 4.1 Estratégia de Segmentação (Chunking & Parsing)

Implementada em `src/extractor.py`, a estratégia é **híbrida**, adaptando-se automaticamente ao tamanho do documento:

#### Full-scan (documentos ≤ 5 páginas)
O texto integral de todas as páginas é extraído com PyMuPDF e enviado ao LLM em um único prompt. Adequado para prévias operacionais curtas — o formato mais comum das incorporadoras de menor porte — que consolidam todas as tabelas em 1 a 3 páginas.

#### Chunking Semântico (documentos > 5 páginas)
Para relatórios completos de resultado (20–50 páginas, que incluem carta aos acionistas, seção de governança, notas explicativas, etc.), o envio integral seria caro e desnecessário. A estratégia:

1. **Extração página a página** com PyMuPDF
2. **Filtro de relevância semântica**: cada página é avaliada contra 14 palavras-chave operacionais:

```python
KEYWORDS_RELEVANTES = [
    "lançamentos", "lancamentos", "vendas contratadas", "vgv",
    "unidades", "estoque", "vso", "velocidade de vendas",
    "landbank", "banco de terrenos", "entregues", "entregas",
    "receita líquida", "receita liquida", "margem bruta",
    "prévia operacional", "resultado operacional", ...
]
```

3. **Concatenação** apenas das páginas que passam no filtro
4. **Truncamento** em 15.000 caracteres como salvaguarda

**Fallback:** se nenhuma página passar no filtro (ex: PDF totalmente em imagem), as 5 primeiras páginas são usadas como fallback, com log de aviso.

**Justificativa da escolha híbrida:** documentos curtos não precisam de overhead de chunking; documentos longos precisam de chunking para controlar custo e latência. O limiar de 5 páginas cobre a maioria das prévias operacionais (que são curtas) com full-scan, reservando o chunking para relatórios trimestrais completos.

### 4.2 Extração via LLM

**Implementação nativa** (sem frameworks declarativos como LOTUS ou DocETL), usando:
- **PyMuPDF (fitz)** para parsing do PDF em texto plano
- **Claude Haiku 4.5** (`claude-haiku-4-5-20251001`) para extração semântica

**Justificativa do modelo:** Haiku foi escolhido sobre Sonnet/Opus por ser o modelo mais econômico da família Claude, com capacidade suficiente para extração estruturada de tabelas financeiras — tarefa bem dentro de suas capacidades, sem necessidade de raciocínio complexo.

### 4.3 Contrato Semântico

O contrato é definido em dois lugares complementares:

#### Prompt de Sistema (blindagem do LLM)

O prompt de sistema em `extractor.py` contém **7 regras críticas**:

```
1. Extraia APENAS valores absolutos (R$ milhões, número de unidades).
2. IGNORE completamente variações percentuais (ex: "+14%", "-32%") —
   elas NÃO devem ser usadas como valores de VGV ou unidades.
3. Para campos não encontrados no documento, retorne exatamente null
   (não zero, não string vazia).
4. Valores monetários devem estar em R$ MILHÕES (converta se necessário:
   R$1 bilhão = R$1.000 milhões).
5. VGV = Valor Geral de Vendas (preço total dos imóveis, não a receita
   contábil reconhecida).
6. O JSON deve seguir EXATAMENTE o schema fornecido. Não invente campos
   extras nem omita campos.
7. Se o documento cobrir múltiplos trimestres, extraia APENAS o trimestre
   mais recente.
```

O prompt de usuário também inclui o **schema JSON esperado explicitamente**, forçando o LLM a produzir saída estruturada mesmo sem suporte nativo a JSON mode:

```json
{
    "empresa": "nome da empresa",
    "ano": 2025,
    "trimestre": "3T",
    "lancamentos_vgv_milhoes": null,
    "lancamentos_unidades": null,
    ...
}
```

#### Modelo Pydantic `ResultadoExtracao` (validação da resposta)

Definido em `src/models.py`, o modelo valida a resposta do LLM antes de qualquer persistência:

| Campo | Tipo | Restrição | Descrição |
|---|---|---|---|
| `empresa` | `str` | obrigatório | Nome da incorporadora |
| `ano` | `int` | 2000 ≤ x ≤ 2100 | Ano de referência |
| `trimestre` | `Trimestre` (enum) | 1T/2T/3T/4T | Trimestre de referência |
| `lancamentos_vgv_milhoes` | `float?` | null se ausente | VGV de lançamentos (R$ mi) |
| `lancamentos_unidades` | `int?` | null se ausente | Unidades lançadas |
| `vendas_vgv_milhoes` | `float?` | null se ausente | VGV de vendas contratadas (R$ mi) |
| `vendas_unidades` | `int?` | null se ausente | Unidades vendidas |
| `vso_percentual` | `float?` | null se ausente | Velocidade de Vendas sobre Oferta (%) |
| `estoque_vgv_milhoes` | `float?` | null se ausente | VGV do estoque (R$ mi) |
| `estoque_unidades` | `int?` | null se ausente | Unidades em estoque |
| `landbank_vgv_milhoes` | `float?` | null se ausente | VGV do banco de terrenos (R$ mi) |
| `entregas_unidades` | `int?` | null se ausente | Unidades entregues |
| `receita_liquida_milhoes` | `float?` | null se ausente | Receita líquida (R$ mi) |
| `margem_bruta_percentual` | `float?` | null se ausente | Margem bruta (%) |
| `divida_liquida_milhoes` | `float?` | null se ausente | Dívida líquida (R$ mi) |
| `fonte_url` | `str?` | injetado pós-LLM | URL do PDF fonte |
| `fonte_hash_sha256` | `str?` | injetado pós-LLM | SHA-256 do arquivo |
| `data_processamento` | `datetime?` | injetado pós-LLM | Timestamp UTC |
| `nome_arquivo` | `str?` | injetado pós-LLM | Nome do arquivo |

**Os campos de linhagem (`fonte_url`, `fonte_hash_sha256`, `data_processamento`, `nome_arquivo`) nunca fazem parte do prompt enviado ao LLM.** São injetados pelo pipeline após a validação Pydantic, garantindo que o LLM não possa forjar ou contaminar a rastreabilidade dos dados.

### 4.4 Resiliência a Variações de Layout

Como a extração é puramente semântica (compreensão do LLM), o pipeline é agnóstico ao layout. O mesmo código funciona para:
- **Tabelas estruturadas** (ex: formato do Boletim de Conjuntura 3T25)
- **Apresentações em slides** (ex: prévias da MRV e Direcional, que costumam ser decks em PDF)
- **Texto narrativo** com métricas embutidas em parágrafos
- **Mistura de formatos** dentro do mesmo documento

Não há coordenadas de pixel, expressões regulares ou regras rígidas de posicionamento — qualquer mudança no design do relatório é transparente para o pipeline.

---

## 5. Camada C — API REST

Implementada em `src/api.py` com FastAPI.

### Endpoints de Consulta

#### `GET /api/health`
Verifica se o serviço está no ar.

**Resposta:**
```json
{"status": "ok", "versao": "1.0.0"}
```

---

#### `GET /api/empresas`
Lista todas as empresas com dados no banco.

**Resposta:**
```json
{"empresas": ["Cury", "Direcional", "MRV", "Tenda"]}
```

---

#### `GET /api/conjuntura`
Consulta métricas operacionais com filtros opcionais.

**Parâmetros de query:**

| Parâmetro | Tipo | Descrição |
|---|---|---|
| `empresa` | string (opcional) | Nome da empresa (case-insensitive) |
| `ano` | inteiro (opcional) | Ano de referência |
| `trimestre` | inteiro 1–4 (opcional) | Número do trimestre |

**Exemplo:**
```
GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3
```

**Resposta:**
```json
{
  "total": 1,
  "dados": [
    {
      "id": 1,
      "empresa": "MRV",
      "ano": 2025,
      "trimestre": "3T",
      "lancamentos_vgv_milhoes": 2547.3,
      "lancamentos_unidades": 5180,
      "vendas_vgv_milhoes": 2310.5,
      "vendas_unidades": 4920,
      "vso_percentual": 31.8,
      "estoque_vgv_milhoes": 7980.0,
      "estoque_unidades": 14850,
      "landbank_vgv_milhoes": 44500.0,
      "entregas_unidades": 6050,
      "receita_liquida_milhoes": null,
      "margem_bruta_percentual": null,
      "divida_liquida_milhoes": null,
      "fonte_url": "https://ri.mrv.com.br/previa-3t25.pdf",
      "fonte_hash_sha256": "a3f8c1d2...",
      "data_processamento": "2026-06-08T11:00:00+00:00",
      "nome_arquivo": "previa-3t25.pdf"
    }
  ]
}
```

---

#### `GET /api/catalogo/documentos`
Retorna o catálogo completo com a linhagem de todos os documentos ingeridos (processados, pendentes e com erro).

**Resposta:**
```json
{
  "documentos": [
    {
      "hash_sha256": "a3f8c1d2...",
      "url": "https://ri.mrv.com.br/previa-3t25.pdf",
      "nome_arquivo": "previa-3t25.pdf",
      "empresa": "MRV",
      "ano": 2025,
      "trimestre": "3T",
      "data_download": "2026-06-08T08:00:12+00:00",
      "data_processamento": "2026-06-08T08:00:45+00:00",
      "status": "processado",
      "erro_mensagem": null
    }
  ]
}
```

---

### Endpoints de Ingestão

#### `POST /api/pipeline/processar`
Dispara o processamento de um PDF a partir de uma URL. Executa em background (retorna imediatamente).

**Body:**
```json
{
  "url_pdf": "https://ri.mrv.com.br/previa-3t25.pdf",
  "empresa": "MRV",
  "ano": 2025,
  "trimestre": "3T"
}
```

**Resposta:**
```json
{"mensagem": "Processamento iniciado", "url": "https://..."}
```

---

#### `POST /api/pipeline/processar-local`
Processa um PDF já presente no sistema de arquivos. Útil para testes com o arquivo de exemplo fornecido.

**Body:**
```json
{
  "caminho_pdf": "/caminho/para/arquivo.pdf",
  "empresa": "MRV",
  "ano": 2025,
  "trimestre": "3T",
  "url_fonte": "arquivo-local"
}
```

---

## 6. Catálogo de Dados e Linhagem

O banco SQLite (`data/catalog.db`) mantém duas tabelas com relacionamento explícito:

### Tabela `documentos`

Registra cada PDF ingerido com sua origem completa:

```sql
CREATE TABLE documentos (
    hash_sha256         TEXT PRIMARY KEY,   -- SHA-256 do conteúdo do arquivo
    url                 TEXT NOT NULL,       -- URL de origem
    nome_arquivo        TEXT NOT NULL,
    empresa             TEXT NOT NULL,
    ano                 INTEGER NOT NULL,
    trimestre           TEXT NOT NULL,
    data_download       TEXT NOT NULL,       -- ISO-8601 UTC
    data_processamento  TEXT,                -- ISO-8601 UTC (null se ainda pendente)
    status              TEXT NOT NULL,       -- 'pendente' | 'processado' | 'erro'
    erro_mensagem       TEXT                 -- detalhes se status = 'erro'
);
```

### Tabela `metricas`

Armazena os valores extraídos com chave estrangeira para o documento fonte:

```sql
CREATE TABLE metricas (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    empresa                 TEXT NOT NULL,
    ano                     INTEGER NOT NULL,
    trimestre               TEXT NOT NULL,
    -- 12 métricas operacionais (todas opcionais / nullable)
    lancamentos_vgv_milhoes REAL,
    lancamentos_unidades    INTEGER,
    vendas_vgv_milhoes      REAL,
    vendas_unidades         INTEGER,
    vso_percentual          REAL,
    estoque_vgv_milhoes     REAL,
    estoque_unidades        INTEGER,
    landbank_vgv_milhoes    REAL,
    entregas_unidades       INTEGER,
    receita_liquida_milhoes REAL,
    margem_bruta_percentual REAL,
    divida_liquida_milhoes  REAL,
    -- Linhagem
    fonte_url               TEXT,
    fonte_hash_sha256       TEXT REFERENCES documentos(hash_sha256),
    data_processamento      TEXT,
    nome_arquivo            TEXT,
    UNIQUE(empresa, ano, trimestre)   -- upsert: reprocessamento atualiza, não duplica
);
```

**Rastreabilidade completa:** para qualquer linha em `metricas`, o campo `fonte_hash_sha256` permite recuperar em `documentos` a URL exata do PDF de onde o número veio, quando foi baixado, quando foi processado e qual o status.

---

## 7. Estrutura de Arquivos

```
marco-marques/projeto-4/
├── src/
│   ├── models.py            # Contrato semântico: Pydantic ResultadoExtracao
│   ├── extractor.py         # Parser PDF (PyMuPDF) + chunking + LLM (Claude)
│   ├── catalog.py           # Catálogo SQLite: documentos + métricas + linhagem
│   ├── crawler.py           # Scraping portais de RI + download de PDFs
│   ├── scheduler_daemon.py  # CronJob APScheduler: polling diário às 08:00 BRT
│   └── api.py               # FastAPI: endpoints REST de consulta e ingestão
├── tests/
│   └── test_pipeline.py     # 22 testes unitários
├── docs/
│   └── relatorio-entrega.md # Este documento
├── data/
│   ├── .gitkeep
│   └── pdfs/
│       └── .gitkeep         # PDFs baixados (ignorados pelo .gitignore)
├── .gitignore
├── .env.example
├── requirements.txt
└── README.md
```

---

## 8. Stack Tecnológico e Justificativas

| Componente | Tecnologia | Versão mínima | Justificativa |
|---|---|---|---|
| LLM | Claude Haiku 4.5 | claude-haiku-4-5-20251001 | Mais econômico da família Claude; suficiente para extração estruturada de tabelas |
| Parser PDF | PyMuPDF (fitz) | ≥ 1.24 | Robusto para PDFs complexos (tabelas, apresentações); mais rápido que pdfplumber para extração de texto puro |
| Contrato semântico | Pydantic v2 | ≥ 2.9 | Validação automática com tipos Python; rejeita campos extras; `null` explícito |
| API REST | FastAPI + Uvicorn | ≥ 0.115 | Autodocumentação OpenAPI embutida; suporte a background tasks nativo |
| Banco de dados | SQLite (stdlib) | — | Portável; zero infraestrutura adicional; suficiente para o volume trimestral esperado |
| Scheduler | APScheduler | ≥ 3.10 | Leve; sem dependência de Redis/Celery/RabbitMQ; timezone-aware |
| HTTP client | requests | ≥ 2.32 | Padrão de mercado; suporte a streaming para download de PDFs grandes |
| Testes | pytest | ≥ 8.3 | Fixtures, parametrização e mocks nativos |

---

## 9. Testes

22 testes unitários em `tests/test_pipeline.py`, organizados em 4 classes:

### `TestModelos` (4 testes)
- Enum `Trimestre` aceita string `"3T"` e converte corretamente
- Campos opcionais são `None` por padrão (não zero)
- Ano fora do intervalo [2000, 2100] levanta `ValidationError`
- Todos os trimestres válidos (1T–4T) são aceitos

### `TestCatalogo` (7 testes)
- Documento novo não aparece como processado
- Salvar métricas marca o documento como `processado` (idempotência)
- Consulta por empresa retorna só os dados corretos
- Consulta por período (ano + trimestre) funciona; período inexistente retorna vazio
- Reprocessar mesmo `(empresa, ano, trimestre)` atualiza os valores, não cria duplicata (upsert)
- `listar_empresas()` retorna as empresas com dados no banco
- `marcar_erro()` atualiza status e persiste a mensagem de erro

### `TestExtractor` (8 testes)
- Hash SHA-256 de bytes é determinístico
- Hash SHA-256 de arquivo funciona corretamente
- Arquivos com conteúdos distintos geram hashes distintos
- Páginas com métricas operacionais passam no filtro de relevância
- Páginas sem métricas (carta, governança) não passam no filtro
- Extração com LLM mockado produz `ResultadoExtracao` válido
- Extração trata corretamente resposta do LLM com markdown (```json ... ```)

### `TestInferirPeriodo` (4 testes)
- Padrão `3T25` → `("3T", 2025)`
- Padrão `1t2024` → `("1T", 2024)`
- Padrão `2025_4T` → `("4T", 2025)`
- Arquivo sem padrão reconhecível → fallback para trimestre atual

**Resultado:** 22/22 testes passando.

---

## 10. Como Executar

### Pré-requisitos
- Python 3.10+
- Chave de API da Anthropic (`ANTHROPIC_API_KEY`)

### Instalação

```bash
# Clonar e entrar na pasta do projeto
cd marco-marques/projeto-4

# Instalar dependências
pip install -r requirements.txt

# Configurar variáveis de ambiente
cp .env.example .env
# Editar .env e adicionar: ANTHROPIC_API_KEY=sk-ant-...
```

### Subir a API

```bash
cd src
uvicorn api:app --reload --port 8000
```

A documentação interativa ficará disponível em `http://localhost:8000/docs`.

### Iniciar o Scheduler de Polling

```bash
cd src
python scheduler_daemon.py
```

O scheduler executa uma varredura imediata ao iniciar e agenda varreduras diárias às 08:00 (BRT).

### Testar com o PDF de Exemplo

Com a API rodando, envie o PDF de exemplo fornecido no repositório:

```bash
curl -X POST "http://localhost:8000/api/pipeline/processar-local" \
  -H "Content-Type: application/json" \
  -d '{
    "caminho_pdf": "../../projeto-individual-4/exemplo_Boletim_Conjuntura_2025_3T.pdf",
    "empresa": "Consolidado",
    "ano": 2025,
    "trimestre": "3T"
  }'
```

### Consultar os Dados

```bash
# Todos os dados disponíveis
curl "http://localhost:8000/api/conjuntura"

# Filtrar por empresa e período
curl "http://localhost:8000/api/conjuntura?empresa=MRV&ano=2025&trimestre=3"

# Ver linhagem completa
curl "http://localhost:8000/api/catalogo/documentos"
```

### Rodar os Testes

```bash
# Da raiz do projeto (marco-marques/projeto-4/)
pytest tests/ -v
```

---

## 11. Critérios de Avaliação — Mapeamento

### Qualidade do Contrato Semântico
- Prompt com 7 regras críticas explícitas, incluindo proibição de usar variações percentuais como valores
- Validação Pydantic v2 na saída do LLM: tipos errados são rejeitados antes de tocar o banco
- Campos ausentes são explicitamente `null` — o LLM é instruído a não alucinar valores

### Resiliência contra Variações de Layout
- Extração puramente semântica: sem regex, sem coordenadas de pixel, sem regras de posicionamento
- Funciona para tabelas, slides e texto narrativo
- Chunking semântico por keywords garante que a identificação das páginas relevantes também seja independente de layout

### Extração de Valores Absolutos
- Regra explícita no prompt (regra 2): "IGNORE completamente variações percentuais"
- O schema JSON fornecido ao LLM usa nomes descritivos (`lancamentos_vgv_milhoes`) que não podem ser confundidos com percentuais

### Modelagem Temporal e API
- Enum `Trimestre` com valores `1T`–`4T` evita inconsistências (ex: "Q3", "3°T", "terceiro trimestre")
- Constraint `UNIQUE(empresa, ano, trimestre)` no banco previne dados duplicados para o mesmo período
- API aceita `trimestre` como inteiro (1–4) e converte para o formato interno `"3T"`, seguindo o exemplo do enunciado (`trimestre=3`)
