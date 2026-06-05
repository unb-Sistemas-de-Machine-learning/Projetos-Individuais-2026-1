"""Central configuration loaded from environment variables."""
import os
from pathlib import Path

DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql://uda:uda_secret@localhost:5432/uda_pipeline",
)
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.groq.com/openai/v1")
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "llama-3.3-70b-versatile")
STORAGE_PATH: Path = Path(os.getenv("STORAGE_PATH", "storage/pdfs"))
SCHEDULE_HOUR: int = int(os.getenv("SCHEDULE_HOUR", "8"))

STORAGE_PATH.mkdir(parents=True, exist_ok=True)

# Monitored companies: name → RI portal URL
COMPANIES: dict[str, str] = {
    "MRV": "https://ri.mrv.com.br",
    "Direcional": "https://ri.direcional.com.br",
    "Cury": "https://ri.cury.net",
}

# Keywords used to detect quarterly operational preview documents
PREVIEW_KEYWORDS: list[str] = [
    "prévia operacional",
    "previa operacional",
    "prévia do resultado",
    "operational preview",
    "resultado preliminar",
]

REQUEST_TIMEOUT: int = 30
REQUEST_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; UDA-Pipeline/1.0; +academic-research)"
    )
}
