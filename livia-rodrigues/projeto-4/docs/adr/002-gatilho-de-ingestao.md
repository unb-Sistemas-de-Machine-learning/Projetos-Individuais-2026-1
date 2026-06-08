# ADR-002: Estratégia do gatilho de ingestão

> **Data:** 2026-06-08
> **Status:** aceita

## Contexto

A camada A precisa observar continuamente as Centrais de Resultados (RI) e disparar a ingestão
quando um PDF novo aparece, **sem sobrecarregar** os servidores das empresas e **sem reprocessar**
arquivos já vistos.

## Alternativas consideradas

### Polling / CronJob
Varrer as páginas de RI em intervalos definidos (ex.: 1x/dia) buscando links de PDF novos.
- **Prós:** funciona para qualquer empresa (não depende de a empresa expor nada); simples e robusto.
- **Contras:** latência até a próxima varredura; precisa de um seletor de links resiliente.

### Webhooks / RSS
Receber a atualização assim que o site publica a notícia de resultado.
- **Prós:** quase tempo real; menos requisições.
- **Contras:** **nem toda** incorporadora oferece RSS/Webhook; acoplamento ao formato de cada site.

## Decisão

Adotado **Polling/CronJob** como estratégia primária (`poll_interval_seconds`, default diário),
com **RSS/Webhook como evolução** onde disponível. Razões:

- É a única opção que **funciona para todas** as 6 empresas do escopo de forma uniforme.
- Um intervalo diário respeita os servidores (a publicação é trimestral — não há urgência de
  segundos).
- A descoberta de links é robusta: casa href **e** texto do link, normalizando acento e separador
  (`Prévia Operacional` ≡ `previa-operacional.pdf`).

**Idempotência** é tratada à parte e independe da estratégia de gatilho: calcula-se o SHA-256 do
PDF e consulta-se o Catálogo **antes** de chamar o LLM; hash já visto é ignorado.

## Consequências

**Positivas:** cobertura uniforme, baixo risco de sobrecarga, sem custo de API em duplicatas.

**Custos/riscos:** atraso de até um intervalo para captar um PDF novo (aceitável); mudança radical
de HTML de um site pode exigir ajustar `pdf_match` daquela fonte (falha isolada, não derruba o lote).

## Referências

- `src/uda/ingestion.py`, `config/sources.yaml`
- Evidência de idempotência: `docs/evidence/03-idempotencia.txt`
