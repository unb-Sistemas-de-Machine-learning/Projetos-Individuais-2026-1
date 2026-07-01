# Changelog

Todas as mudanças notáveis deste projeto são documentadas aqui.
Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/).

---

## [1.0.0] — 2026-06-30

### Adicionado

- **Contrato semântico Pydantic** (`app/models/schema.py`): modelo `MetricasTrimestrais`
  com validação de trimestre (1-4), percentuais no intervalo [-100, 100] e campos opcionais
  para métricas não divulgadas.
- **Catálogo ORM SQLAlchemy** (`app/models/orm.py`): tabelas `documentos` e `metricas`
  com relacionamento de linhagem; `hash_sha256` como chave de idempotência.
- **Idempotência via hash SHA-256** (`app/extraction/hasher.py`): documentos já
  processados são ignorados antes de qualquer chamada cara ao LLM.
- **Chunking híbrido full-scan/semântico** (`app/extraction/pdf_parser.py`): full-scan
  para documentos curtos (≤ 8 páginas), chunking semântico com descarte de páginas
  de baixa densidade para apresentações longas — ver ADR-0003.
- **Extração via Claude API** (`app/extraction/llm_extractor.py`): forced tool call
  com schema derivado diretamente do modelo Pydantic, garantindo saída sempre válida.
- **Cadastro de incorporadoras** (`app/ingestion/companies.py`): MRV, Direcional,
  Tenda, Cury, Plano & Plano, Cyrela.
- **Descoberta de PDFs por heurística** (`app/ingestion/scraper.py`): sem seletor CSS
  fixo por empresa, robusto a mudanças de layout das páginas de RI.
- **Agendador de polling** (`app/ingestion/scheduler.py`): APScheduler com intervalo
  configurável via `POLLING_INTERVAL_HOURS`.
- **Orquestração do pipeline** (`app/pipeline.py`): fluxo completo de scraping →
  hash → extração → persistência, idempotente ponta a ponta.
- **API REST** (`app/api/main.py`): `GET /api/conjuntura` com filtros por empresa/
  ano/trimestre e paginação; `GET /api/documentos/{id}/linhagem` para rastreabilidade.
- **30 testes automatizados** cobrindo todos os módulos sem dependência de rede,
  chave de API ou PDFs reais.
- **5 ADRs** registrando as decisões de arquitetura (LLM, banco, chunking, fallback,
  agendador).
- **Workflow CI** (`.github/workflows/ci.yml`): lint com ruff, testes com pytest,
  verificação de segredos.

### Pendente (fora do escopo desta entrega)

- Validação com PDFs reais e chave de API Anthropic ativa (ver `docs/notas-de-validacao.md`).
- Implementação do fallback multimodal (renderizar página como imagem) — ver ADR-0004.
- Substituição de APScheduler por GitHub Actions agendado em produção — ver ADR-0005.
- Documentação HTML gerada via Sphinx ou MkDocs.

---

## [Unreleased]

_(Próximas versões irão aqui)_
