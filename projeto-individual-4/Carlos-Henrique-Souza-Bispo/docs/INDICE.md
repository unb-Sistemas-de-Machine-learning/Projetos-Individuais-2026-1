# ðŸ—ï¸ Pipeline UDA â€” Guia de Skills
> **AnÃ¡lise de Dados NÃ£o Estruturados: Setor Habitacional Brasileiro**

Este conjunto de skills guia a implementaÃ§Ã£o completa do pipeline descrito no desafio prÃ¡tico.

---

## ðŸ“š Ãndice de Skills

| Arquivo | Assunto | Quando Ler |
|---------|---------|------------|
| `SKILL_00_ARQUITETURA.md` | VisÃ£o geral, stack tecnolÃ³gica, estrutura de pastas | **Primeiro â€” sempre** |
| `SKILL_01_SCRAPING_RI.md` | Scraping dos portais RI das incorporadoras | ApÃ³s implementar DB e LLM |
| `SKILL_02_PDF_PROCESSING.md` | ExtraÃ§Ã£o de texto e chunking semÃ¢ntico | ApÃ³s definir o contrato |
| `SKILL_03_LLM_EXTRACTION.md` | IntegraÃ§Ã£o com Gemini API para extrair dados | ApÃ³s chunking |
| `SKILL_04_CONTRATO_SEMANTICO.md` | Modelos Pydantic e validaÃ§Ã£o | **Segundo â€” antes de tudo** |
| `SKILL_05_CATALOGO_DADOS.md` | Banco SQLite, linhagem, idempotÃªncia | Terceiro |
| `SKILL_06_API_REST.md` | FastAPI: endpoints, schemas, main.py | Por Ãºltimo |
| `requirements.txt` | DependÃªncias Python | Na criaÃ§Ã£o do ambiente virtual |

---

## ðŸš€ Ordem de ImplementaÃ§Ã£o Recomendada

```
SKILL_00 â†’ SKILL_04 â†’ SKILL_05 â†’ SKILL_02 â†’ SKILL_03 â†’ SKILL_01 â†’ SKILL_06
(visÃ£o)   (contrato)  (banco)    (PDF)       (LLM)      (scraper)  (API)
```

**Por que essa ordem?**
- VocÃª precisa saber **o que extrair** (SKILL_04) antes de extrair
- O banco precisa existir antes de salvar dados
- Testar o LLM localmente com um PDF Ã© mais rÃ¡pido que depender do scraper

---

## ðŸ¢ Empresas Cobertas

| Empresa | Portal RI | Tipo de RelatÃ³rio |
|---------|-----------|-------------------|
| MRV | ri.mrv.com.br | PrÃ©via Operacional (slides) |
| Cury | ri.cury.com.br | PrÃ©via Operacional (tabelas) |
| Tenda | ri.construtora-tenda.com | PrÃ©via Operacional (misto) |
| Plano & Plano | ri.planoplano.com.br | PrÃ©via Operacional |
| Direcional | ri.direcional.com.br | PrÃ©via Operacional |
| Pacaembu | ri.pacaembuconstrutora.com.br | PrÃ©via Operacional |

---

## ðŸ“Š Dados ExtraÃ­dos por Empresa/Trimestre

| Campo | Tipo | ObrigatÃ³rio |
|-------|------|-------------|
| `lancamentos_unidades` | int | NÃ£o (null se ausente) |
| `lancamentos_vgv_milhoes` | float | NÃ£o |
| `vendas_unidades` | int | NÃ£o |
| `vendas_vgv_milhoes` | float | NÃ£o |
| `vso_percentual` | float | NÃ£o |
| `estoque_unidades` | int | NÃ£o |
| `fonte_pdf_url` | str | **Sim** (linhagem) |
| `fonte_pdf_hash` | str | **Sim** (idempotÃªncia) |

---

## ðŸ”‘ Exemplo de Chamada Ã  API Final

```
GET /api/conjuntura?ano=2025&trimestre=3

Resposta:
{
  "total": 6,
  "dados": [
    { "empresa": "MRV", "trimestre": "3T2025", "lancamentos_unidades": 7432, ... },
    { "empresa": "Cury", "trimestre": "3T2025", "lancamentos_unidades": 1850, ... },
    ...
  ],
  "total_lancamentos_unidades": 28500,
  "total_vendas_unidades": 26300
}
```

---

## âš ï¸ Armadilhas Comuns (e como evitar)

| Armadilha | SoluÃ§Ã£o |
|-----------|---------|
| LLM retorna variaÃ§Ãµes (%) em vez de valores absolutos | System prompt proÃ­be explicitamente variaÃ§Ãµes |
| Mesmo PDF processado duas vezes | SHA-256 no catÃ¡logo + `is_hash_known()` |
| VGV em R$ mil vs. R$ milhÃµes | Prompt solicita normalizaÃ§Ã£o para milhÃµes |
| PDF com tabela como imagem | Fallback para Gemini multimodal |
| Site usa JavaScript | Fallback com Selenium |
| Nome da empresa com variaÃ§Ãµes | `normalize_company_name()` no Pydantic |

---

*Skills criadas para o desafio prÃ¡tico de Pipeline UDA â€” UnB/2026-1*

