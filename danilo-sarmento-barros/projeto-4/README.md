# Projeto 4 - Pipeline UDA (Setor Habitacional)

## Arquitetura
Esta aplicação foi construída com a estrutura inspirada em boas práticas modulares (`src/`, `tests/`, `scripts/`).
No entanto, a **implementação interna** é original, utilizando `Instructor` para garantir a blindagem do Contrato Semântico via Pydantic diretamente na extração do LLM (Gemini).

## Como rodar localmente
1. Configure `.env` copiando o `env.example`.
2. Instale dependências: `pip install -r requirements.txt`
3. Inicie a API: `python src/api/main.py`
4. Acesse o Swagger em `http://localhost:8000/docs`.

## Testes
Rode `pytest tests/` para validar o contrato semântico.
