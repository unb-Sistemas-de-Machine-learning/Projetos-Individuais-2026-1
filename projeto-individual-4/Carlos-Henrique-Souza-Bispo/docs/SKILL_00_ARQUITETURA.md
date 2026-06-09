# SKILL 00 â€” Arquitetura Geral do Pipeline UDA
> **Pipeline de AnÃ¡lise de Dados NÃ£o Estruturados â€” Setor Habitacional**

---

## O Que Este Projeto Faz

Transforma PDFs de prÃ©vias operacionais das incorporadoras (MRV, Cury, Tenda, Plano & Plano, Direcional, Pacaembu) em dados estruturados consultÃ¡veis via API REST, alimentando o **Boletim de Conjuntura do Setor Habitacional** do MinistÃ©rio das Cidades.

---

## VisÃ£o Geral da Arquitetura (3 Camadas)

```
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  CAMADA A â€” EXTRAÃ‡ÃƒO CONTÃNUA                               â”‚
â”‚                                                             â”‚
â”‚  Scheduler (APScheduler)  â†’  Scraper RI  â†’  Dedup (SHA-256) â”‚
â”‚        â†“ diÃ¡rio                  â†“               â†“          â”‚
â”‚   cron job                 requests +      CatÃ¡logo SQLite   â”‚
â”‚                            BeautifulSoup   (jÃ¡ processado?)  â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                               â”‚ novo PDF detectado
                               â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  CAMADA B â€” PROCESSAMENTO LLM (UDA)                         â”‚
â”‚                                                             â”‚
â”‚  Download PDF  â†’  Chunking  â†’  Gemini API  â†’  ValidaÃ§Ã£o     â”‚
â”‚      â†“              â†“              â†“             â†“          â”‚
â”‚  /tmp/pdf      PyMuPDF        ExtraÃ§Ã£o      Pydantic         â”‚
â”‚                semÃ¢ntico      estruturada   ContratoDados    â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
                               â”‚ dados validados
                               â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  CAMADA C â€” SERVIÃ‡O (API REST)                              â”‚
â”‚                                                             â”‚
â”‚  SQLite/PostgreSQL  â†’  FastAPI  â†’  GET /api/conjuntura      â”‚
â”‚       â†“                   â†“            ?empresa=MRV          â”‚
â”‚  Linhagem de dados    Pydantic      &ano=2025&trimestre=3   â”‚
â”‚  (URL + hash + data)  schemas                               â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
```

---

## Stack TecnolÃ³gica Recomendada

| Componente          | Biblioteca/Ferramenta  | Por quÃª                              |
|---------------------|------------------------|--------------------------------------|
| Agendamento         | `APScheduler`          | Simples, in-process, sem Redis       |
| Scraping web        | `requests` + `BeautifulSoup4` | Leve, direto ao ponto        |
| Parsing PDF         | `PyMuPDF (fitz)`       | RÃ¡pido, extrai texto e imagens       |
| LLM Engine          | `google-genai` (Gemini) | Extracao estruturada de tabelas PT-BR |
| Contrato semÃ¢ntico  | `pydantic v2`          | ValidaÃ§Ã£o forte, JSON nativo         |
| Banco de dados      | `SQLite` + `SQLAlchemy`| Zero configuraÃ§Ã£o, portÃ¡vel          |
| API REST            | `FastAPI`              | Async, docs automÃ¡ticas (Swagger)    |
| DeduplicaÃ§Ã£o        | `hashlib` (SHA-256)    | Embutido no Python                   |

---

## Estrutura de Pastas do Projeto

```
uda-pipeline/
â”œâ”€â”€ main.py                  # Entry point: inicia scheduler + API
â”œâ”€â”€ requirements.txt
â”‚
â”œâ”€â”€ scraper/
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ scheduler.py         # APScheduler: roda diariamente
â”‚   â”œâ”€â”€ ri_scraper.py        # Detecta novos PDFs nos portais RI
â”‚   â””â”€â”€ companies.py         # URLs e configs de cada incorporadora
â”‚
â”œâ”€â”€ processing/
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ pdf_reader.py        # Extrai texto do PDF com PyMuPDF
â”‚   â”œâ”€â”€ chunker.py           # Divide documento em chunks semÃ¢nticos
â”‚   â”œâ”€â”€ llm_extractor.py     # Chama Gemini API para extrair dados
â”‚   â””â”€â”€ validator.py         # Valida via Pydantic (Contrato SemÃ¢ntico)
â”‚
â”œâ”€â”€ catalog/
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ models.py            # SQLAlchemy: tabelas DB
â”‚   â”œâ”€â”€ catalog_db.py        # CRUD + verificaÃ§Ã£o de hash
â”‚   â””â”€â”€ lineage.py           # Registra linhagem de cada dado
â”‚
â”œâ”€â”€ api/
â”‚   â”œâ”€â”€ __init__.py
â”‚   â”œâ”€â”€ app.py               # FastAPI app
â”‚   â”œâ”€â”€ routes.py            # Endpoints /api/conjuntura
â”‚   â””â”€â”€ schemas.py           # Pydantic response schemas
â”‚
â””â”€â”€ data/
    â”œâ”€â”€ catalog.db           # SQLite database
    â””â”€â”€ pdfs/                # PDFs baixados (cache local)
```

---

## Fluxo de Dados Completo (Passo a Passo)

```
1. Scheduler dispara (ex: 08:00 todo dia)
        â”‚
2. ri_scraper.py acessa cada portal RI
        â”‚
3. Encontrou novo link de PDF?
   â”œâ”€â”€ NÃƒO â†’ para aqui, prÃ³ximo ciclo amanhÃ£
   â””â”€â”€ SIM â†’ baixa o PDF
              â”‚
4. Calcula SHA-256 do PDF
        â”‚
5. Hash jÃ¡ existe no catalog.db?
   â”œâ”€â”€ SIM â†’ ignora (idempotÃªncia)
   â””â”€â”€ NÃƒO â†’ continua
              â”‚
6. pdf_reader.py extrai texto por pÃ¡gina
        â”‚
7. chunker.py identifica seÃ§Ã£o de tabelas operacionais
        â”‚
8. llm_extractor.py envia chunks para Gemini com system prompt
        â”‚
9. Gemini retorna JSON estruturado
        â”‚
10. Pydantic valida o JSON (ContratoDados)
    â”œâ”€â”€ InvÃ¡lido â†’ registra erro no catalog.db, alerta
    â””â”€â”€ VÃ¡lido â†’ salva no banco + registra linhagem
                  â”‚
11. FastAPI serve GET /api/conjuntura
```

---

## InstalaÃ§Ã£o do Ambiente

```bash
# Criar ambiente virtual
python -m venv venv
source venv/bin/activate  # Linux/Mac
# ou
venv\Scripts\activate     # Windows

# Instalar dependÃªncias
pip install google-genai pymupdf pydantic fastapi uvicorn \
            sqlalchemy apscheduler requests beautifulsoup4 \
            python-dotenv httpx

# VariÃ¡veis de ambiente (.env)
echo "GEMINI_API_KEY=sua-chave-gemini" > .env
```

---

## SequÃªncia de ImplementaÃ§Ã£o Recomendada

Siga esta ordem para implementar o projeto sem se perder:

1. **SKILL_04** â€” Contrato SemÃ¢ntico (Pydantic): defina o modelo de dados PRIMEIRO
2. **SKILL_05** â€” CatÃ¡logo de Dados: configure o banco SQLite
3. **SKILL_02** â€” Processamento de PDF: extraia e faÃ§a chunking
4. **SKILL_03** â€” ExtraÃ§Ã£o LLM: integre com Gemini API
5. **SKILL_01** â€” Scraping RI: detecte novos PDFs
6. **SKILL_06** â€” API REST: exponha os dados via FastAPI

> **Dica de ouro:** Comece pelo Contrato SemÃ¢ntico (SKILL_04). 
> Se vocÃª nÃ£o souber **exatamente** o que quer extrair, o LLM vai "inventar" dados.
> O modelo Pydantic Ã© o alicerce de todo o pipeline.

---

## MÃ©tricas que o Pipeline Deve Extrair

Baseado no Boletim de Conjuntura 3T25, o pipeline deve extrair:

| Campo                 | Tipo    | DescriÃ§Ã£o                              | Exemplo      |
|-----------------------|---------|----------------------------------------|--------------|
| `empresa`             | str     | Nome da incorporadora                  | "MRV"        |
| `ano`                 | int     | Ano de referÃªncia                      | 2025         |
| `trimestre`           | int     | Trimestre (1-4)                        | 3            |
| `lancamentos_unidades`| int     | Unidades lanÃ§adas no trimestre         | 7.432        |
| `lancamentos_vgv`     | float   | VGV lanÃ§amentos (R$ milhÃµes)           | 2.100,5      |
| `vendas_unidades`     | int     | Unidades vendidas no trimestre         | 6.891        |
| `vendas_vgv`          | float   | VGV vendas (R$ milhÃµes)                | 1.950,2      |
| `vso`                 | float   | Velocidade de Vendas sobre Oferta (%)  | 18.5         |
| `estoque_unidades`    | int     | Unidades em estoque                    | 31.200       |
| `fonte_pdf_url`       | str     | URL do PDF original                    | "https://..." |
| `fonte_pdf_hash`      | str     | SHA-256 do arquivo                     | "a3f2..."    |
| `data_extracao`       | datetime| Quando foi processado                  | 2025-10-15   |

> **ATENÃ‡ÃƒO:** O Boletim de Conjuntura mostra apenas **percentuais de variaÃ§Ã£o**.
> As prÃ©vias operacionais individuais de cada empresa tÃªm os **valores absolutos**.
> O pipeline deve extrair os valores absolutos das prÃ©vias, nÃ£o as variaÃ§Ãµes.

---

## PrÃ³ximos Passos

- Leia **SKILL_04_CONTRATO_SEMANTICO.md** para definir o modelo Pydantic
- Leia **SKILL_05_CATALOGO_DADOS.md** para configurar o banco de dados
- Siga a ordem recomendada de implementaÃ§Ã£o acima

