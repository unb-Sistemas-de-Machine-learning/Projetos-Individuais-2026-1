"""
Extractor: use Instructor + Groq (OpenAI-compatible) to extract
OperationalMetrics from text chunks via structured output.
"""
import logging

import instructor
from openai import OpenAI

from app.config import GROQ_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL
from app.processing.chunker import Chunk
from app.schemas.operational import OperationalMetrics

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """
You are a financial data extraction specialist focused on Brazilian real-estate companies.

Your task is to extract operational metrics from Quarterly Operational Preview documents
(Prévia Operacional Trimestral).

## Strict rules

1. Extract ONLY absolute values (e.g. "R$ 1.200 milhões"), never percentages or growth rates.
2. Ignore marketing highlights, YoY comparisons, and forward-looking statements.
3. Do NOT infer or estimate any number. If a value is not explicitly stated, return null.
4. Monetary values must be expressed in R$ millions (BRL).
5. If VSO appears as a percentage (e.g. "18%"), convert to decimal (0.18).
6. Record the page number where the primary data table was found (source_page).
7. Respond exclusively with the structured JSON defined by the schema — no extra commentary.
8. Never fabricate data. Precision and absence of hallucination are paramount.
"""


def _build_client() -> instructor.Instructor:
    raw_client = OpenAI(
        api_key=GROQ_API_KEY,
        base_url=OPENAI_BASE_URL,
    )
    return instructor.from_openai(raw_client)


_client: instructor.Instructor | None = None


def _get_client() -> instructor.Instructor:
    global _client
    if _client is None:
        _client = _build_client()
    return _client


def extract_metrics(
    chunks: list[Chunk],
    company: str,
    source_url: str,
) -> OperationalMetrics | None:
    """
    Send the concatenated chunk text to the LLM and return
    a validated OperationalMetrics instance, or None on failure.

    We concatenate all chunks into a single prompt to give the model
    full document context while keeping costs low via chunking.
    """
    if not chunks:
        logger.warning("No chunks to extract from for %s", company)
        return None

    document_text = "\n\n---\n\n".join(
        f"[Page {c.page_number}]\n{c.text}" for c in chunks
    )

    user_prompt = (
        f"Company: {company}\n"
        f"Source URL: {source_url}\n\n"
        f"Document content:\n\n{document_text}"
    )

    try:
        result: OperationalMetrics = _get_client().chat.completions.create(
            model=OPENAI_MODEL,
            response_model=OperationalMetrics,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_retries=2,
        )
        logger.info(
            "Extraction successful for %s Q%s/%s",
            result.company,
            result.quarter,
            result.year,
        )
        return result

    except Exception as exc:
        logger.error("LLM extraction failed for %s: %s", company, exc)
        return None
