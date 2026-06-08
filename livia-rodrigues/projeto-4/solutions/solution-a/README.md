# Solution A — Full-Scan + LLM nativo (baseline)

## Visão geral

A abordagem mais simples: extrair o texto integral do PDF (PyMuPDF) e mandar **tudo** no
prompt de um único LLM, pedindo o JSON do contrato. Sem segmentação, sem recuperação seletiva.

## Como funciona

1. `parsing.extract_text` lê o PDF inteiro.
2. O texto completo vai no prompt do LLM com o Contrato Semântico.
3. A resposta é validada pelo Pydantic e gravada no catálogo.

## Pontos fortes

- Implementação mínima; nada de heurística de chunking.
- Preserva 100% do contexto — nenhuma tabela é cortada ao meio.
- Ótimo para prévias curtas (a maioria das prévias operacionais).

## Limitações

- **Custo e latência** crescem linearmente com o tamanho do documento; boletins/relatórios
  longos ficam caros e lentos.
- Risco de estourar a janela de contexto em documentos extensos.
- Sem filtragem, manda muito "ruído" (capa, disclaimers) ao LLM.

## Quando seria a escolha certa

Se o escopo fosse **apenas** prévias operacionais curtas e o volume baixo, A bastaria.
Como o desafio exige rodar também em boletins consolidados e ser econômico, A vira o
**baseline** — incorporado dentro da Solução B como o caminho `full_scan` para documentos curtos.

## Evidências

A estratégia `full_scan` aparece nas evidências de execução em
[`../../docs/evidence/01-run-once-offline.json`](../../docs/evidence/01-run-once-offline.json)
(campo `strategy`).
