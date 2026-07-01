# ADR-0002: SQLite como banco de dados padrão para desenvolvimento

**Data:** 2026-06-01  
**Status:** aceito  
**Decisora:** Maria Eduarda Denis

## Contexto

O pipeline precisa persistir o catálogo de documentos e as métricas extraídas. A
escolha do banco impacta a reprodutibilidade do ambiente local e a complexidade da
entrega de prova de conceito.

## Decisão

Usar SQLite como banco padrão (variável `DATABASE_URL` em `.env`), sem nenhum
servidor externo. A troca para Postgres em produção é feita apenas alterando
`DATABASE_URL` — o restante do código (ORM, API) é agnóstico ao dialeto.

## Consequências

**Positivas:**
- Ambiente de desenvolvimento zerado funciona com `pip install -r requirements.txt`
  sem Docker, Postgres ou serviços externos.
- Testes de integração usam SQLite em memória (`sqlite:///:memory:`) com `StaticPool`,
  isolados e rápidos.

**Negativas:**
- SQLite não suporta escritas concorrentes — em produção com múltiplos workers do
  Uvicorn, usar Postgres obrigatoriamente.
- Arquivos `.db` não são versionados (`.gitignore`) — estado do banco não é
  reproduzível entre desenvolvedoras sem dump.

## Como validar esta decisão

`pytest tests/test_orm_lineage.py tests/test_pipeline.py` — todos os testes de
integração passam sem nenhuma dependência externa além do Python.

**Resultado da validação:** todos os testes passam localmente em 2026-06-30.
