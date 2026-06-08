# Workflow Runbook — operação do pipeline

Passo a passo para instalar, rodar, observar fontes, subir a API e gerar evidências.

## 1. Pré-requisitos

- Python 3.11+
- (Opcional) `ANTHROPIC_API_KEY` para o modo `live`. Sem chave, tudo roda em `offline`.

## 2. Instalação

```bash
cd livia-rodrigues/projeto-4
pip install -r requirements.txt
```

## 3. Modos de execução

### a) Rodar um ciclo (ingestão + extração)

```bash
# Offline (default) — usa as fontes locais de config/sources.yaml (Boletim 3T25)
python -m src.cli run-once

# Apenas fontes locais (ignora web)
python -m src.cli run-once --no-web

# Live (Claude) — exige a chave
UDA_LLM_MODE=live ANTHROPIC_API_KEY=sk-... python -m src.cli run-once
```

### b) Observar fontes continuamente (polling)

```bash
python -m src.cli watch --interval 86400   # varre 1x/dia
```

### c) Subir a API REST

```bash
python -m src.cli serve            # http://127.0.0.1:8000
# Docs interativas: http://127.0.0.1:8000/docs
```

Exemplos de consulta:

```bash
curl "http://127.0.0.1:8000/api/conjuntura?empresa=MRV&ano=2025&trimestre=3"
curl "http://127.0.0.1:8000/api/empresas"
curl "http://127.0.0.1:8000/api/documentos"     # catálogo + linhagem
```

## 4. Variáveis de ambiente

| Variável | Default | Função |
| --- | --- | --- |
| `UDA_LLM_MODE` | `offline` | `offline` (determinístico) ou `live` (chama o LLM) |
| `UDA_LLM_PROVIDER` | `anthropic` | provedor do LLM |
| `UDA_LLM_MODEL` | `claude-sonnet-4-6` | modelo usado no modo live |
| `ANTHROPIC_API_KEY` | — | obrigatória no modo live |
| `UDA_FULLSCAN_THRESHOLD` | `12000` | limiar (chars) entre full-scan e chunking |

## 5. Testes

```bash
python -m pytest          # 19 testes (contrato, resiliência, idempotência, e2e)
```

## 6. Regenerar evidências

```bash
python -m scripts.gerar_evidencias    # reescreve docs/evidence/
```

## 7. Troubleshooting

- **`UDA_LLM_MODE=live` sem chave** → erro explícito pedindo `ANTHROPIC_API_KEY`. Use `offline`.
- **Fonte web fora do ar** → a falha é por fonte e não derruba o lote; veja o log `[ingestion]`.
- **Plugin pytest de terceiros quebrando a coleta** → `pytest.ini` já desabilita autoload do
  `pytest-flask` global.
