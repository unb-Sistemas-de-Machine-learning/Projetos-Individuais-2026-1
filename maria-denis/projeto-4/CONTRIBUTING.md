# Guia de Contribuição

## 1. Padrão de mensagens de commit (convenção interna, não oficial da disciplina)

```
<tipo>(<escopo opcional>): <descrição no imperativo, minúscula, sem ponto final>

<corpo opcional: explique o PORQUÊ, não o "o quê" — o diff já mostra o quê>

<rodapé opcional: Refs #<issue>, BREAKING CHANGE: ...>
```

### Tipos permitidos

| Tipo       | Quando usar                                                                 |
|------------|------------------------------------------------------------------------------|
| `feat`     | nova funcionalidade visível para quem usa o pipeline/API                    |
| `fix`      | correção de bug                                                             |
| `docs`     | só documentação (README, ADR, docstrings, comentários) — zero lógica       |
| `style`    | formatação, lint, espaçamento — sem mudança de comportamento               |
| `refactor` | reestruturação de código sem mudar comportamento nem corrigir bug          |
| `perf`     | melhoria de performance (ex: reduzir tokens enviados ao LLM)               |
| `test`     | adição/ajuste de testes — sem mudança em código de produção                |
| `build`    | dependências, `pyproject.toml`/`requirements.txt`, empacotamento           |
| `ci`       | pipelines de integração contínua (`.github/workflows/*`)                   |
| `chore`    | tarefas de manutenção que não se encaixam acima (ex: `.gitignore`)         |
| `revert`   | reversão de um commit anterior                                             |

### Escopos sugeridos (mapeiam para as camadas do pipeline)

`ingestion` · `extraction` · `models` · `api` · `pipeline` · `tests` · `docs` · `ci`

### Exemplos reais para este projeto

```
feat(extraction): adicionar fallback de imagem para páginas com pouco texto
fix(ingestion): corrigir deduplicação de links de PDF por URL absoluta
docs(adr): registrar decisão de chunking híbrido full-scan/semântico
test(models): cobrir validação de percentual fora do intervalo [-100,100]
refactor(pipeline): extrair lógica de renderização de página para função própria
build: migrar gerenciamento de dependências para Poetry
ci: adicionar etapas de lint, teste e build de docs no GitHub Actions
chore: atualizar .gitignore para ignorar artefatos do sphinx
```

### Regras inegociáveis

1. **Commits atômicos**: um commit = uma mudança logicamente completa.
   Nunca misture `feat` com `fix` não relacionado no mesmo commit.
2. **Histórico progressivo**: commits devem refletir a ordem real de
   desenvolvimento, espaçados no tempo. Um único commit gigante no dia
   da entrega é o pior cenário possível para a nota de processo.
3. **Mensagem no imperativo**: "adicionar", não "adicionado" ou
   "adicionando".
4. **Nunca commitar segredos**: chaves de API, `.env` — confira o
   `.gitignore` antes de cada commit (`git status` primeiro).
5. **Todo commit que altera comportamento testável vem com teste no
   mesmo commit** (ou no commit imediatamente seguinte, nunca "depois").
6. **Todo commit que adiciona/altera uma decisão de arquitetura
   relevante deve referenciar ou criar o ADR correspondente** em
   `docs/adr/` (ver seção 3).

## 2. Branches

> Modelo confirmado para este projeto: **fork** do repositório da
> disciplina. `main` aqui é a branch local sincronizada com
> `upstream/main` (o repositório da disciplina) — nenhum commit do
> projeto entra nela diretamente. Todo o trabalho do projeto acontece
> em `dev` (no seu fork) e nas branches de feature abaixo, sempre
> dentro de `<seu-nome>/projeto-4/`. A entrega final é um PR de
> `<seu-fork>:dev` para `<repositorio-da-disciplina>:main`. Como o
> projeto é individual, as branches `feature/*` abaixo são só
> organização pessoal de trabalho, não unidades de revisão por terceiros.

```
main (= upstream/main)  nunca recebe commit direto; só sync (git merge upstream/main)
  └─ dev                branch de trabalho do projeto, no seu fork
       ├─ feature/<escopo>-<descricao-curta>   ex: feature/extraction-fallback-imagem
       ├─ fix/<escopo>-<descricao-curta>       ex: fix/ingestion-dedup-url
       └─ docs/<descricao-curta>               ex: docs/adr-chunking
```

- Crie a branch a partir de `dev`, sempre atualizada (`git pull origin dev --rebase`).
- Nomes de branch em minúsculas, palavras separadas por `-`.
- Nunca commitar direto em `main` ou `dev` — regra oficial do README do
  repositório da disciplina: *"Sempre abra um Pull Request para cada
  nova submissão — não faça push direto na branch principal."*
- Sincronize `main` com o upstream periodicamente:
  `git fetch upstream && git checkout main && git merge upstream/main`,
  depois traga isso para `dev` (`git checkout dev && git merge main`).

## 3. Pull Requests — padrão oficial da disciplina

> Esta seção reproduz, sem adaptação, o "Padrão de Pull Request" do
> README oficial do repositório (`Projetos-Individuais-2026-1`). É a
> única exigência de processo realmente documentada pela disciplina —
> siga-a à risca, é o que será avaliado.

Um bom PR não é "bonito" — é operacional. Deve permitir que outra
pessoa entenda rapidamente o que foi feito, por quê, como validar e
quais são os impactos.

**1. Título** — verbo no imperativo, curto e específico.
Exemplos: `Add MLflow tracking to training pipeline`,
`Refactor data ingestion for reproducibility`,
`Fix model inference bug in API endpoint`.

**2. Contexto / Problema** — por que esse PR existe.

**3. O que foi feito** — bullets objetivos, sem narrativa longa.

**4. Como testar / validar** — **obrigatório**. Sem isso, o PR está incompleto.

**5. Impacto / Riscos** — o que pode quebrar, o que não é afetado.

**6. Evidências** (quando aplicável) — prints, métricas, logs, output da API.

**7. Checklist** (opcional, mas recomendado):
- [ ] Código testado
- [ ] Pipeline executa do início ao fim
- [ ] Documentação atualizada

### Exemplo (adaptado deste projeto)

```markdown
Title: Add semantic extraction fallback for slide-based reports

## Context
Some incorporadoras publish operational previews as slide presentations
instead of tables, where most text is embedded in images/charts. The
pipeline was failing to extract metrics from these documents.

## What was done
- Added page-level text-density check in pdf_parser.py
- Rendered low-text pages as PNG and sent them as multimodal input
- Documented the decision in docs/adr/0004

## How to test
- Run: python -m app.pipeline against a slide-based sample PDF
- Check GET /api/documentos/{id}/linhagem for confianca_extracao
- Run: pytest tests/ -v

## Impact
- Affects extraction layer only; no change to API contract
- Increases token cost for slide-heavy documents

## Evidence
- Screenshot of /docs Swagger UI showing extracted metrics
```

### Erros comuns a evitar (citados no README oficial)

- Mensagens vagas como `"Ajustes no código"` ou `"Melhorias diversas"`.
- PR sem instrução de como testar.
- PR sem contexto.
- PR gigante sem explicação.

> **Regra de ouro do README oficial**: *"Um bom PR permite que alguém
> revise sem precisar abrir o código inteiro."*

## 4. Documentação obrigatória a cada entrega

- Toda função pública e toda classe Pydantic/SQLAlchemy tem docstring
  explicando o "porquê", não só o "o quê" (o "o quê" já está no nome).
- README atualizado sempre que uma interface (CLI, endpoint, variável
  de ambiente) mudar — no mesmo PR, nunca depois.
- Toda decisão de arquitetura relevante (gatilho de ingestão, estratégia
  de chunking, escolha do motor de extração, modelagem do catálogo,
  estratégia multimodal) tem um ADR em `docs/adr/` — ver template em
  `docs/adr/0000-template.md`.
- `CHANGELOG.md` atualizado a cada PR mergeado em `dev`.