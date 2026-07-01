# Notas de Validação — Pipeline UDA (Conjuntura Habitacional)

Este documento registra os resultados das validações manuais do pipeline,
conforme exigido pelas Fases 1-3 do `plan.md`. Itens marcados como
**bloqueado** dependem de recursos externos (chave de API ativa ou PDFs reais)
não disponíveis no ambiente de desenvolvimento atual.

---

## Fase 1 — Validação do scraper (coleta real)

**Data:** 2026-06-30  
**Bloqueador:** URLs das páginas de RI das incorporadoras requerem conexão de rede
ativa. Os testes unitários (`tests/test_ingestion_scraper.py`) cobrem o parsing
com HTML mockado e passam 100%, mas a validação com as páginas reais não foi
executada.

**Empresas cadastradas e URLs a validar:**

| Empresa      | URL RI | Status |
|--------------|--------|--------|
| MRV          | https://ri.mrv.com.br/informacoes-financeiras/central-de-resultados | pendente |
| Direcional   | https://ri.direcional.com.br/informacoes-financeiras/central-de-resultados | pendente |
| Tenda        | https://ri.tendaconstrutora.com.br/informacoes-financeiras/central-de-resultados | pendente |
| Cury         | https://ir.cury.com.br/informacoes-financeiras/central-de-resultados | pendente |
| Plano & Plano | https://ri.planoeaplano.com.br/informacoes-financeiras/central-de-resultados | pendente |
| Cyrela       | https://ri.cyrela.com.br/informacoes-financeiras/central-de-resultados | pendente |

**Próximo passo:** rodar `python -m app.pipeline` com rede ativa e atualizar a
tabela acima com os resultados reais (PDFs encontrados, erros de acesso, necessidade
de Playwright para páginas SPA).

---

## Fase 2 — Validação da extração semântica

**Data:** 2026-06-30  
**Bloqueadores:**
1. **Chave de API Anthropic:** a variável `ANTHROPIC_API_KEY` não está configurada
   no ambiente de desenvolvimento. Sem ela, qualquer chamada a
   `llm_extractor.extrair_metricas` falha com `AuthenticationError`.
2. **PDFs reais:** os PDFs de exemplo (boletim trimestral em tabela + apresentação
   em slide) ainda não foram obtidos manualmente. Devem ser colocados em
   `data/pdfs/exemplos/` (diretório gitignored).

**Checklist quando desbloqueado:**
- [ ] Configurar `ANTHROPIC_API_KEY` no `.env`
- [ ] Obter PDF em formato tabela (ex: boletim 3T25 de alguma das incorporadoras)
- [ ] Obter PDF em formato slide (ex: prévia MRV 1T26)
- [ ] Rodar `python -c "from app.pipeline import processar_documento; ..."`
      para cada PDF e registrar aqui:
  - Estratégia escolhida (full-scan ou chunking semântico)
  - `confianca_extracao` de cada campo
  - Se fallback de imagem ativou para alguma página
  - Quais campos saíram `None` e por quê

---

## Fase 3 — Validação do catálogo e linhagem

**Data:** 2026-06-30  
**Bloqueador:** depende da Fase 2 (nenhum documento processado ainda).

**Próximo passo:**
1. Processar ao menos 1 documento (Fase 2)
2. Subir a API: `uvicorn app.api.main:app --reload`
3. Verificar em `http://localhost:8000/docs`:
   - `GET /api/conjuntura` retorna a métrica processada
   - `GET /api/documentos/{id}/linhagem` mostra `url_origem` e `hash_sha256` corretos
4. Registrar o resultado aqui

---

## Testes automatizados (evidência disponível)

Os seguintes testes passam 100% sem dependência de rede, chave de API ou PDFs reais:

```
pytest tests/ -v
```

| Módulo testado | Testes | Status em 2026-06-30 |
|----------------|--------|----------------------|
| hasher.py | 3 | PASSED |
| schema.py (validação Pydantic) | 3 | PASSED |
| pdf_parser.py | 4 | PASSED |
| llm_extractor.py (com mock) | 3 | PASSED |
| orm.py (SQLite :memory:) | 2 | PASSED |
| scraper.py (com HTML mockado) | 6 | PASSED |
| pipeline.py (com mocks) | 2 | PASSED |
| api/main.py (TestClient) | 6 | PASSED |

**Total: 29 testes passando** sem nenhuma dependência externa.
