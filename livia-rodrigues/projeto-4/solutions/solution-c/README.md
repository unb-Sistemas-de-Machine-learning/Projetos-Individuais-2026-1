# Solution C — Framework declarativo de UDA (LOTUS / DocETL)

## Visão geral

Em vez de um motor próprio, integrar um **framework declarativo** especializado em dados não
estruturados — como **LOTUS** (operadores semânticos `sem_extract`, `sem_filter`) ou **DocETL**
(pipelines multi-agente com operadores de map/reduce semântico). O contrato continua sendo a
referência de validação (Pydantic/JSON Schema), mas a orquestração da extração é delegada ao
framework.

## Como funcionaria

1. Carregar os PDFs como documentos do framework.
2. `sem_filter` para reter apenas trechos com tabelas operacionais/financeiras.
3. `sem_extract` (ou pipeline DocETL) para projetar os campos do contrato.
4. Validar a saída no Pydantic e gravar no mesmo catálogo/linhagem.

## Pontos fortes

- Menos código de orquestração; operadores semânticos prontos e testados pela comunidade.
- Otimizações nativas (reordenação, cache, amostragem) que reduzem custo em escala.
- Excelente para **documentos muito grandes** e corpora extensos.

## Limitações

- Dependência pesada e curva de aprendizado; menos controle fino sobre prompts e NULL.
- Maturidade/instalação variável; pode ser exagero para prévias curtas.
- Comportamento de extração mais "caixa-preta", o que atrita com o objetivo de **auditabilidade**.

## Quando seria a escolha certa

Se o volume e o tamanho dos documentos crescessem muito (centenas de relatórios longos por
trimestre), o ganho de otimização do framework compensaria a perda de controle. Fica registrada
como **caminho de evolução** do projeto.

## Evidências

Não implementada neste repositório (decisão registrada no
[ADR-001](../../docs/adr/001-escolha-da-solucao.md)); descrita aqui como alternativa comparativa.
