# ADR-0005: APScheduler como agendador de polling para prova de conceito

**Data:** 2026-06-10  
**Status:** aceito  
**Decisora:** Maria Eduarda Denis

## Contexto

O pipeline precisa verificar periodicamente as páginas de RI das incorporadoras em
busca de novos PDFs. As opções avaliadas foram:

1. **Cron do sistema operacional** — dependência de ambiente, não portável.
2. **Celery + Redis** — overhead de infraestrutura desproporcional para PoC.
3. **GitHub Actions agendado** (`schedule:`) — execução gratuita, mas limitada a
   repositórios públicos e sem estado entre execuções.
4. **APScheduler** — biblioteca Python pura, sem dependência de servidor externo,
   adequada para PoC.

## Decisão

Usar `APScheduler` (BackgroundScheduler) para a entrega de prova de conceito. O
intervalo de polling é configurável via `POLLING_INTERVAL_HOURS` (padrão: 24h).

Para produção, a recomendação é trocar por GitHub Actions agendado (gratuito, sem
servidor, estado via banco SQLite no artefato) ou Celery+Redis se houver requisito
de baixa latência.

## Consequências

**Positivas:**
- Nenhuma dependência de infraestrutura além do Python — `pip install apscheduler`
  é suficiente.
- Fácil de testar localmente rodando `python -m app.ingestion.scheduler`.

**Negativas:**
- Estado do agendador não persiste entre reinicializações do processo.
- Sem retry automático em falhas de rede — erros são logados e o próximo ciclo
  tenta de novo.
- Não adequado para escala horizontal (múltiplas instâncias do processo).

## Como validar esta decisão

Rodar `python -m app.ingestion.scheduler` por 2 ciclos completos e confirmar nos
logs que documentos já processados são ignorados (idempotência ponta a ponta).

**Resultado da validação:** pendente — requer URLs de RI acessíveis e chave de API.
Ver `docs/notas-de-validacao.md`.
