# Plano de Arquitetura: Pipeline UDA (Danilo Sarmento Barros)

## 1. Objetivo
Estruturar um Pipeline de UDA (Unstructured Data Analysis) resiliente e testável para ingestão de dados de relatórios trimestrais do Setor Habitacional.

## 2. Decisões Arquiteturais
- **Extração com LLM e Contrato Semântico**: Utilizamos a biblioteca `instructor` e o LLM `Gemini-1.5-Pro`. O `instructor` impõe schemas do Pydantic (nosso `ExtracaoConjuntura`) nativamente no fluxo do Gemini, barrando valores em formato incorreto ou % de variações.
- **Idempotência no Catálogo**: O banco SQLite guarda o Hash (SHA-256) do PDF. Isso evita enviar PDFs repetidos para a API paga do LLM.
- **Semantic Chunking com PyMuPDF**: Extraímos o PDF de forma semântica, priorizando páginas ricas em métricas operacionais para reduzir o volume de tokens e custo.

## 3. Estrutura
Foi adotada uma estrutura baseada em boas práticas: separação de `/src/core`, `/src/processing`, e scripts automatizados em `/scripts/`, além de testes em `/tests/`.
