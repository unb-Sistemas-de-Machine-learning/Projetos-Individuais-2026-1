# Mission Brief

> **Aluna:** Livia Rodrigues
> **Matrícula:** `<preencher>`
> **Domínio:** Consolidação automatizada de prévias operacionais de incorporadoras (RI) para o Boletim de Conjuntura do Setor Habitacional

---

## 1. Objetivo do agente

Transformar **dados não estruturados** (prévias operacionais e boletins em PDF, publicados
nas Centrais de Resultados/RI das construtoras) em um **banco relacional consultável** de
métricas absolutas (lançamentos e vendas), servido por **API REST**, com **linhagem** completa
até o PDF de origem. A leitura é feita por **LLM com contrato semântico**, não por regras
rígidas de layout.

## 2. Problema que ele resolve

O Ministério das Cidades precisa consolidar trimestralmente dados das maiores incorporadoras,
mas esses dados ficam pulverizados em PDFs com layouts heterogêneos (tabela, slides) que mudam
a cada trimestre e que destacam **porcentagens de variação** convenientes ao marketing. Extrair
isso manualmente é lento e frágil; extrair com regex/coordenadas quebra a cada mudança de design.

## 3. Usuários-alvo

- **Analistas do setor público** (Ministério das Cidades) que produzem o Boletim de Conjuntura.
- **Sistemas a jusante** que consomem a API para dashboards e séries temporais.

## 4. Contexto de uso

Processo **assíncrono e orientado a eventos**: o pipeline observa as Centrais de Resultados
(polling diário) e, ao detectar um PDF novo, dispara ingestão → extração → catálogo. A consulta
é feita sob demanda via API (`GET /api/conjuntura?empresa=MRV&ano=2025&trimestre=3`).

## 5. Entradas e saídas esperadas

| Item | Descrição |
| --- | --- |
| **Entrada** | PDF de prévia operacional / boletim coletado na Central de Resultados (RI). |
| **Formato da entrada** | Arquivo PDF (layout livre: tabela, slides, comunicado). |
| **Saída** | Registros `(empresa, ano, trimestre, métricas absolutas, linhagem)` no catálogo + JSON via API. |
| **Formato da saída** | JSON validado pelo Contrato Semântico (Pydantic); métricas ausentes = `null`. |

## 6. Limites do agente

### O que o agente faz
- Detecta PDFs novos nas Centrais de Resultados sem reprocessar duplicatas (hash SHA-256).
- Extrai **valores absolutos** de lançamentos e vendas (VGV e unidades) com LLM.
- Valida tudo contra o Contrato Semântico e registra linhagem até o PDF de origem.
- Serve os dados por API filtrável por empresa e período.

### O que o agente NÃO faz
- **Não** extrai nem confia em porcentagens de variação destacadas pelo RI (são ignoradas).
- **Não** inventa valores: o que não está no documento vira `NULL`.
- **Não** depende de coordenadas fixas de PDF nem de regex de layout específico.
- **Não** tem interface gráfica (fora do escopo de avaliação).

## 7. Critérios de aceitação

- Roda com sucesso em **pelo menos dois layouts** diferentes (tabela vs. slides), extraindo os
  mesmos valores absolutos.
- Idempotência verificada: o mesmo PDF não é reenviado ao LLM.
- API responde aos filtros `empresa`, `ano`, `trimestre` com a linhagem embutida.
- Contrato Semântico rejeita saídas inválidas (tipos errados, valores impossíveis, campos extras).
- Suíte de testes automatizada cobrindo contrato, resiliência, idempotência e e2e.

## 8. Riscos

| Risco | Probabilidade | Impacto | Mitigação |
| --- | --- | --- | --- |
| LLM alucina valor inexistente | Média | Alto | Contrato Pydantic + prompt "ausente=NULL, nunca inventar"; `extra="forbid"`. |
| Empresa muda layout do PDF | Alta | Médio | Extração semântica por LLM (não por regex/coordenadas); chunking por contexto. |
| Confundir % de variação com valor absoluto | Alta | Alto | Regra explícita no contrato e no prompt; teste dedicado. |
| Site de RI fora do ar / muda URL | Média | Baixo | Falha por fonte isolada não derruba o lote; fontes locais para reprocesso. |
| Custo de API ao reprocessar | Média | Médio | Idempotência por hash antes de qualquer chamada ao LLM. |

## 9. Evidências necessárias

- [x] Extração de valores absolutos em 2 layouts (`docs/evidence/02-resiliencia-dois-layouts.json`).
- [x] Boletim só com %% → métricas NULL (`docs/evidence/05-boletim-percentual-vira-null.json`).
- [x] Idempotência por hash (`docs/evidence/03-idempotencia.txt`).
- [x] Catálogo com linhagem (`docs/evidence/04-catalogo-linhagem.json`).
- [x] Respostas da API (`docs/evidence/06-api-respostas.json`).
- [x] Saída da suíte de testes (`docs/evidence/07-pytest.txt`).
