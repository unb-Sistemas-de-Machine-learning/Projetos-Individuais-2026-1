# PLAN.md — Roteiro de execução do Pipeline de UDA (Conjuntura Habitacional)

> **Para o Claude Code**: este arquivo é a fonte única de verdade do
> que falta fazer. Execute as fases em ordem. Cada fase só é
> considerada concluída quando o código, os testes **e** a
> documentação relacionada estiverem feitos — nunca só o código. Marque
> os checkboxes (`- [x]`) conforme avança e faça commit dessa mudança
> de status junto com o trabalho da fase. Releia a seção "Regras
> inegociáveis" antes de cada commit.

## Por que este arquivo existe

A nota deste projeto não é só "o pipeline funciona" — o README oficial
da disciplina (Sistemas de Machine Learning) deixa claro que um bom PR
é avaliado por contexto, evidência de teste e clareza, não só pelo
código. Histórico de commits ruim e zero documentação tira nota pior
do que um pipeline parcial muito bem documentado e versionado. Otimize
para as duas coisas, mas nunca sacrifique documentação para "terminar
mais rápido".

> **Pendente de confirmação**: o README do repositório lista o "Projeto
> 4" da disciplina como "Construção Auditável de Agente de IA" — Mission
> Brief, 3 soluções, ADRs, evidências e Merge-Readiness Pack. Os ADRs já
> existem (`docs/adr/`); Mission Brief, comparação formal de 3 soluções
> e Merge-Readiness Pack ainda não. Confirme com o professor/monitor se
> esse formato genérico se aplica a este desafio específico (pipeline de
> UDA) antes da Fase 7 — se sim, este plano precisa de uma fase extra.

## Regras inegociáveis (valem para TODA fase abaixo)

1. **Commits**: seguir exatamente o padrão descrito em
   `CONTRIBUTING.md` (Conventional Commits adaptado). Resumo rápido:
   `<tipo>(<escopo>): <descrição no imperativo>`, tipos =
   `feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert`,
   escopos = `ingestion|extraction|models|api|pipeline|tests|docs|ci`.
2. **Commits atômicos e progressivos**: nunca acumular o trabalho de
   uma fase inteira em um único commit. Cada tarefa marcada `[ ]→[x]`
   abaixo deve gerar pelo menos um commit próprio.
3. **Toda fase termina com documentação atualizada**: README (se a
   interface mudou), ADR novo ou atualizado (se a decisão mudou),
   docstrings nas funções/classes tocadas, `CHANGELOG.md`.
4. **Toda mudança de comportamento vem com teste no mesmo commit.**
5. **Nunca commitar segredos.** Antes de cada commit: `git status` e
   confirme que `.env` não está staged.
6. **Branches**: criar a partir de `dev`, nome `feature/<escopo>-<algo>`
   ou `fix/<escopo>-<algo>`, PR de volta para `dev` com pelo menos uma
   revisão antes do merge (ver `CONTRIBUTING.md`, seção 2-3).
7. **Idioma**: manter consistência — código e nomes de variáveis em
   português (já é o padrão deste repo), commits também em português,
   seguindo os exemplos do `CONTRIBUTING.md`.

---

## Fase -1 — Antes de tudo (bootstrap e decisões administrativas)

> Esta fase é manual, do humano — não delegar ao Claude Code. Ela
> existe porque o scaffold atual é só um conjunto de arquivos, **sem
> nenhum histórico de git ainda**. Soltar o Claude Code direto nele sem
> passar por aqui primeiro resulta em um commit inicial gigante, que
> contraria a regra de "commits atômicos e progressivos" desde o dia 1.

### Decisões administrativas

- [x] Data de entrega confirmada: **01/07/2026** (não é mais 08.06 —
      essa data já tinha passado quando o plano foi montado).
- [x] Modelo de repositório confirmado: **fork** do repositório da
      disciplina, trabalho numa branch própria do fork, entrega via
      **Pull Request** do fork de volta para o repositório da
      disciplina. Os comandos de bootstrap abaixo já refletem esse
      modelo (fork + upstream + PR), não o de repositório próprio
      isolado.
- [x] Confirmado pelo README oficial da disciplina: projeto **individual**
      ("Repositório destinado aos projetos individuais") — não há
      divisão de camada entre integrantes a decidir.

### Acesso e ambiente

- [ ] Criar/confirmar chave da Anthropic API com billing ativo. Antes
      de rodar o pipeline inteiro, testar uma chamada mínima (5 linhas
      de script, sem PDF nenhum) só para isolar problema de chave/
      billing de problema de código.
- [ ] Instalar Python 3.12+, Git e, se for adotar a Fase 0 abaixo,
      Poetry.
- [ ] Obter manualmente 1-2 PDFs reais (um em tabela, um em
      apresentação/slide) — são insumo direto das Fases 1-2 e não
      dependem de nenhum código ainda, então podem ser buscados em
      paralelo a tudo isso.

### Bootstrap do repositório (modelo: fork + PR)

Transformar o scaffold em histórico de commits atômicos — não um
commit único — seguindo exatamente o padrão do `CONTRIBUTING.md`, já
dentro da estrutura de entrega exigida (`<seu-nome>/projeto-4/`):

```bash
# 1. No GitHub: clique em "Fork" no repositório da disciplina (interface web)

# 2. Clonar o SEU fork (não o repositório original da disciplina)
git clone <url-do-seu-fork>
cd <nome-do-repo-da-disciplina>

# 3. Apontar para o repositório original, para conseguir sincronizar depois
git remote add upstream <url-do-repositorio-da-disciplina>
git fetch upstream

# 4. Garantir que sua branch principal está sincronizada com o upstream
git checkout main
git merge upstream/main

# 5. Criar a branch de trabalho do projeto (equivalente ao "dev" do CONTRIBUTING.md)
git checkout -b dev

# 6. Criar a pasta de entrega exigida pelo enunciado e copiar o scaffold pra dentro dela
mkdir -p <seu-nome>/projeto-4
cp -r /caminho/para/uda-pipeline/. <seu-nome>/projeto-4/

# 7. Comitar em pedaços atômicos, sempre dentro de <seu-nome>/projeto-4/
git add <seu-nome>/projeto-4/.gitignore <seu-nome>/projeto-4/.env.example <seu-nome>/projeto-4/requirements.txt
git commit -m "chore: estrutura inicial de configuracao do projeto"

git add <seu-nome>/projeto-4/app/models/schema.py
git commit -m "feat(models): definir contrato semantico em pydantic"

git add <seu-nome>/projeto-4/app/models/orm.py <seu-nome>/projeto-4/app/database.py
git commit -m "feat(models): modelar catalogo de dados e linhagem"

git add <seu-nome>/projeto-4/app/extraction/hasher.py <seu-nome>/projeto-4/tests/test_hasher_and_schema.py
git commit -m "feat(extraction): implementar idempotencia via hash sha-256"

git add <seu-nome>/projeto-4/app/extraction/pdf_parser.py
git commit -m "feat(extraction): implementar chunking full-scan e semantico"

git add <seu-nome>/projeto-4/app/extraction/llm_extractor.py
git commit -m "feat(extraction): implementar extracao via claude api com structured outputs"

git add <seu-nome>/projeto-4/app/ingestion/companies.py
git commit -m "feat(ingestion): cadastrar empresas monitoradas"

git add <seu-nome>/projeto-4/app/ingestion/scraper.py
git commit -m "feat(ingestion): implementar descoberta de pdfs por padrao, sem css fixo"

git add <seu-nome>/projeto-4/app/ingestion/scheduler.py
git commit -m "feat(ingestion): implementar agendador de polling continuo"

git add <seu-nome>/projeto-4/app/pipeline.py <seu-nome>/projeto-4/app/config.py
git commit -m "feat(pipeline): orquestrar ingestao, extracao e catalogo"

git add <seu-nome>/projeto-4/app/api/
git commit -m "feat(api): expor endpoint rest de conjuntura"

git add <seu-nome>/projeto-4/README.md
git commit -m "docs: documentar arquitetura e instrucoes de uso"

git add <seu-nome>/projeto-4/docs/adr/
git commit -m "docs(adr): registrar decisoes de arquitetura 0001 a 0005"

git add <seu-nome>/projeto-4/CONTRIBUTING.md <seu-nome>/projeto-4/CHANGELOG.md <seu-nome>/projeto-4/plan.md
git commit -m "docs: adicionar guia de contribuicao, changelog e plano de execucao"

git add <seu-nome>/projeto-4/.github/workflows/ci.yml
git commit -m "ci: configurar pipeline de build, lint, teste e docs"

# 8. Subir a branch dev para o SEU fork (nunca direto para o upstream)
git push -u origin dev
```

> **Atenção ao caminho `.github/workflows/ci.yml`**: se o repositório
> da disciplina já usa Actions na raiz, mover o workflow para dentro de
> `<seu-nome>/projeto-4/` pode não disparar automaticamente — confirme
> com o monitor se CI por aluno é esperado ou se só a raiz do repo roda
> Actions. Se não houver suporte, mantenha o arquivo mesmo assim (conta
> como evidência de processo) e rode os mesmos comandos localmente.

> A partir daqui, toda nova tarefa das Fases 0-8 sai de `dev` (do seu
> fork) em branches `feature/*`/`fix/*` próprias, sempre dentro de
> `<seu-nome>/projeto-4/`. Sincronize periodicamente com o curso:
> `git fetch upstream && git checkout main && git merge upstream/main`.

### Abrindo o Pull Request final (Fase 8)

Quando o projeto estiver pronto: abra o PR pela interface do GitHub
comparando `base: <repositorio-da-disciplina>:main` ←
`compare: <seu-fork>:dev`. O diff do PR mostrará a pasta
`<seu-nome>/projeto-4/` inteira mais o histórico de commits atômicos —
é esse histórico que os monitores vão revisar, então ele precisa estar
limpo (ver "Definition of Done" no final deste arquivo) antes de abrir.

### Só depois disso, acionar o Claude Code

- [ ] Abrir o repositório no Claude Code (terminal, VS Code ou app).
- [ ] Na primeira instrução, apontar explicitamente para `plan.md` e
      `CONTRIBUTING.md` (ex: "Leia plan.md e CONTRIBUTING.md por
      completo. Execute a Fase 0 agora, respeitando as regras
      inegociáveis de commit, sem pular documentação.").
- [ ] Revisar o primeiro lote de commits antes de deixar o Claude Code
      avançar para a fase seguinte — principalmente nas Fases 1-2, que
      envolvem decisões de extração que afetam a nota de conteúdo, não
      só de processo.

## Fase 0 — Governança e CI (fundação antes de codar)

- [x] Nomes dos decisores nos ADRs já ajustados para Maria Eduarda
      Denis (projeto individual, não equipe).
- [ ] Migrar o gerenciamento de dependências de `requirements.txt` para
      **Poetry** (`pyproject.toml`), mantendo `requirements.txt` como
      export (`poetry export`) só por conveniência de quem não usa
      Poetry. Isso não é uma exigência documentada desta disciplina
      especificamente, mas é boa prática de build reprodutível — avalie
      se vale o esforço dado o prazo, é opcional.
- [ ] Adicionar `ruff` (lint) e `mypy` ou `pyright` (type checking) como
      dependências de desenvolvimento.
- [ ] Validar que `.github/workflows/ci.yml` (já criado) passa
      localmente antes de subir: `ruff check app/ tests/` e
      `pytest tests/ -v`.
- [ ] Trocar o job `docs` do CI de uma verificação simples para um
      build real (Sphinx com `autodoc` lendo as docstrings de `app/`,
      ou MkDocs com `mkdocstrings` — qualquer um serve como evidência de
      documentação gerada, escolha um e documente a escolha em
      `docs/adr/0006-ferramenta-de-documentacao.md` usando o template).
- [ ] Configurar proteção da branch `main` (e `dev`, se possível) no
      GitHub: exigir PR + 1 review antes de merge.

**Commits esperados nesta fase**: `build: migrar para poetry`,
`ci: configurar build de documentação com sphinx`, `docs(adr): registrar
escolha da ferramenta de documentação`.

## Fase 1 — Validar a coleta real (scraper)

- [ ] Confirmar/corrigir as URLs em `app/ingestion/companies.py` para
      cada incorporadora (sites de RI mudam de endereço).
- [ ] Rodar `python -m app.pipeline` e registrar, em
      `docs/notas-de-validacao.md` (criar), quais empresas o scraper
      encontrou PDFs corretamente e quais falharam.
- [ ] Para qualquer site que carregue a lista via JavaScript/SPA,
      avaliar troca de `requests` por Playwright **só** dentro de
      `scraper.py` — registrar essa decisão como ADR se for adotada.
- [ ] Adicionar teste com HTML mockado (sem rede) cobrindo
      `_parece_relevante` e `descobrir_novos_documentos` —
      isso é testável offline e hoje não tem cobertura.
- [ ] Atualizar `README.md` (seção "Limitações conhecidas") com o
      resultado real da validação.

**Commits esperados**: `fix(ingestion): atualizar URLs das centrais de
resultados`, `test(ingestion): cobrir parsing de links com HTML
mockado`, `docs: registrar resultado da validação do scraper`.

## Fase 2 — Validar a extração semântica nos dois layouts

- [ ] Obter manualmente um PDF em formato tabela (ex: boletim 3T25) e
      um em formato slide (ex: prévia MRV 1T26) — colocar em
      `data/pdfs/exemplos/` (gitignored, não versionar os PDFs em si,
      só os resultados da validação).
- [ ] Rodar `app.pipeline.processar_documento` manualmente para os
      dois e registrar em `docs/notas-de-validacao.md`: estratégia
      escolhida (full-scan vs chunking), `confianca_extracao` de cada
      campo, se o fallback de imagem (ADR-0004) ativou no slide.
- [ ] Se algum campo do Contrato Semântico (`schema.py`) sair errado
      de forma sistemática, ajustar a `description` do campo ou o
      `SYSTEM_PROMPT` em `llm_extractor.py` — nunca "corrigir" com
      regex no resultado, isso violaria o requisito do desafio.
- [ ] Adicionar pelo menos um teste de **validação** do schema
      Pydantic (ex: `MetricasTrimestrais` rejeita `trimestre=5`,
      aceita `vso_percentual=None`).
- [ ] Atualizar ADR-0002, 0003 e 0004 com o resultado real da
      validação (seção "Como validar esta decisão" → preencher com o
      resultado obtido, não só o comando).

**Commits esperados**: `test(models): cobrir validação de trimestre e
percentual`, `docs(adr): atualizar ADR-0004 com resultado da validação
em slide real`.

## Fase 3 — Catálogo e linhagem

- [ ] Rodar a API local e consultar `GET /api/documentos/{id}/linhagem`
      para um documento processado na Fase 2 — confirmar que
      `url_origem`, `hash_sha256` e as métricas derivadas aparecem
      corretos.
- [ ] Adicionar teste de integração leve usando SQLite em memória
      (`sqlite:///:memory:`) que cria um `Documento` e uma `Metrica` e
      confere o relacionamento de linhagem via ORM.
- [ ] Documentar no README como trocar para Postgres em produção
      (já há uma nota — só validar que está correta).

**Commits esperados**: `test(models): cobrir relacionamento de
linhagem com sqlite em memória`.

## Fase 4 — Camada de serviço (API)

- [ ] Conferir que as `description` dos parâmetros em
      `app/api/main.py` aparecem corretas em `/docs` (Swagger UI
      gerado automaticamente pelo FastAPI) — isso conta como
      documentação "viva" da API para o desafio.
- [ ] Adicionar teste com `TestClient` do FastAPI para
      `GET /api/conjuntura` (com banco SQLite de teste populado).
- [ ] Adicionar paginação ou limite de resultados se o catálogo
      crescer muito (`LIMIT`/`OFFSET` ou `page`/`page_size`) — registre
      a decisão em ADR se for não-trivial.

**Commits esperados**: `test(api): cobrir endpoint /api/conjuntura com
testclient`, `feat(api): adicionar paginação ao endpoint de conjuntura`.

## Fase 5 — Orquestração contínua (scheduler)

- [ ] Rodar `python -m app.ingestion.scheduler` por um ciclo completo
      e confirmar nos logs que documentos já processados são
      ignorados no ciclo seguinte (idempotência ponta a ponta).
- [ ] Decidir e documentar (README + ADR se relevante) como isso vai
      rodar de fato na entrega: processo local, CronJob, GitHub Actions
      agendado (`schedule:` no workflow) — escolher o que for viável
      para a apresentação do projeto.

**Commits esperados**: `docs: documentar estratégia de execução do
agendador para a entrega`.

## Fase 6 — Qualidade geral

- [ ] `pytest tests/ -v --cov=app` e checar cobertura — meta razoável:
      ≥ 70% nos módulos puros (`hasher.py`, `pdf_parser.py`,
      `schema.py`); módulos que dependem de rede/LLM podem ficar
      abaixo, mas devem ter ao menos um teste com mocks.
- [ ] Adicionar mocks (`unittest.mock` ou `pytest-mock`) para
      `llm_extractor.extrair_metricas` e `scraper.baixar_pdf`, para que
      `app/pipeline.py` tenha teste de orquestração sem precisar de
      rede nem chave de API real no CI.
- [ ] Rodar `ruff check` e corrigir todos os warnings antes da entrega.

**Commits esperados**: `test(pipeline): cobrir orquestração com mocks
de llm e scraper`, `style: corrigir warnings de lint`.

## Fase 7 — Documentação final

- [ ] Gerar a documentação HTML (Sphinx/MkDocs, decidido na Fase 0) a
      partir das docstrings — publicar via GitHub Pages se o tempo
      permitir (forte sinal de qualidade para os monitores).
- [ ] Revisar `README.md` de ponta a ponta: arquitetura, como rodar,
      decisões, limitações — deve estar 100% alinhado com o estado
      real do código nesta data.
- [ ] Conferir que todos os ADRs (`docs/adr/0001` a `0005`, mais
      qualquer um novo criado nas fases acima) estão com status
      `aceito` e seção "Como validar" preenchida com resultado real,
      não só o comando.
- [ ] Atualizar `CHANGELOG.md` movendo itens de `[Unreleased]` para
      uma seção de versão (ex: `[1.0.0] - 2026-06-30`).
- [ ] Revisar o histórico de commits inteiro
      (`git log --oneline dev`) e confirmar que conta uma história
      coerente — se houver commits tipo "wip" ou "ajustes", considerar
      um `rebase -i` de limpeza **antes** de abrir o PR final (nunca
      depois de revisado por outra pessoa).

**Commits esperados**: `docs: revisar readme final`, `docs: publicar
documentação gerada via sphinx`, `chore: preparar changelog para
release`.

## Fase 8 — Preparação da entrega

- [x] Data de entrega confirmada pela professora da Disciplina de GCES: **01/07/2026** (quando encerramos a matéria) (ver Fase -1).
- [x] Modelo de entrega confirmado: PR do seu fork para o repositório
      da disciplina (ver comandos na Fase -1) — a estrutura
      `<seu-nome>/projeto-4/` já deve existir desde o primeiro commit,
      não só no final.
- [ ] Sincronizar com o upstream antes de abrir o PR final, pra reduzir
      risco de conflito: `git fetch upstream && git checkout dev && git
      merge upstream/main`.
- [ ] Abrir o Pull Request final seguindo **exatamente** o "Padrão de
      Pull Request" do README oficial da disciplina (reproduzido em
      `CONTRIBUTING.md`, seção 3): título no imperativo, Contexto/
      Problema, O que foi feito, Como testar/validar (obrigatório),
      Impacto/Riscos, Evidências, Checklist.
- [ ] Preparar a apresentação, se houver, cobrindo: arquitetura,
      decisões (ADRs) e demonstração ao vivo do endpoint
      `/api/conjuntura`.

---

## Definition of Done (checklist final antes do PR)

- [ ] `pytest tests/ -v` passa 100%.
- [ ] `ruff check app/ tests/` sem erros.
- [ ] CI (`.github/workflows/ci.yml`) verde no GitHub.
- [ ] README reflete o estado real do código.
- [ ] 5 ADRs (mínimo) com status `aceito` e validação preenchida.
- [ ] CHANGELOG atualizado.
- [ ] Histórico de commits limpo, atômico, em conventional commits,
      sem segredos.
- [ ] Pipeline validado em pelo menos 2 layouts diferentes de PDF
      (requisito explícito do desafio).
- [ ] `.env` real **não** está no repositório (só `.env.example`).