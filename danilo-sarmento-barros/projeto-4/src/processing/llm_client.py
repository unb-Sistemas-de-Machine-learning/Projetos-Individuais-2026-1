import instructor
from google import genai
from typing import Type, TypeVar
from pydantic import BaseModel
from src.core.config import settings

T = TypeVar('T', bound=BaseModel)

def get_llm_client():
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não está configurada no .env")
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return instructor.from_gemini(client=client, mode=instructor.Mode.GEMINI_JSON)

def extract_structured_data(text: str, response_model: Type[T]) -> T:
    client = get_llm_client()
    prompt = f"""
    Extraia as métricas financeiras e operacionais absolutas da prévia operacional.
    REGRAS CRÍTICAS:
    1. Ignore percentuais de variação (ex: +15% a/a).
    2. Converta valores textuais ('1,2 bilhão') para números absolutos (1200000000).
    3. Retorne null para métricas ausentes.
    
    TEXTO:
    {text}
    """
    
    return client.chat.completions.create(
        model="gemini-1.5-pro",
        messages=[{"role": "user", "content": prompt}],
        response_model=response_model,
        max_retries=3
    )
