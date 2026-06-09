import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from contract import ExtracaoResultado, ConjunturaHabitacional
from typing import List

load_dotenv()


def extract_metrics_with_gemini(text: str) -> List[ConjunturaHabitacional]:
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    model_id = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")

    prompt = (
        "Você é um analista de engenharia de dados focado no setor habitacional do Brasil. "
        "Leia o texto extraído da prévia operacional (Relatório de RI) e extraia de forma rigorosa as métricas de negócio. "
        "Atenção: Ignore percentuais de variações destacadas no marketing e extraia SOMENTE os valores brutos operacionais "
        "do trimestre em questão. "
        "Se o documento consolidar mais de uma empresa ou trimestre, retorne um registro para cada combinação. "
        "Trate qualquer métrica ausente como nula (null).\n\n"
        f"TEXTO DO RELATÓRIO:\n{text[:60000]}"
    )

    max_retries = 4
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model=model_id,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ExtracaoResultado,
                    temperature=0.0,
                ),
            )
            if not response.text:
                raise ValueError(
                    "Resposta vazia do LLM (possível bloqueio de safety ou contexto sem dados)."
                )
            resultado = ExtracaoResultado.model_validate_json(response.text)
            return resultado.registros
        except Exception as e:
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 20
                    print(f"\n[Aviso] Limite de requisições da API atingido (429). Aguardando {wait_time}s antes de tentar novamente...")
                    time.sleep(wait_time)
                else:
                    print("\n[Erro] Cota gratuita diária excedida.")
                    raise e
            else:
                raise e
