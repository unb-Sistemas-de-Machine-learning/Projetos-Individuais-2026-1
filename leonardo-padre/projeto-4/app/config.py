"""Configuração central carregada de variáveis de ambiente."""
import os
from pathlib import Path

DATABASE_URL: str = os.getenv(
    "DATABASE_URL", "postgresql://uda:uda_secret@localhost:5432/uda_pipeline"
)
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.groq.com/openai/v1")
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "llama-3.3-70b-versatile")
STORAGE_PATH: Path = Path(os.getenv("STORAGE_PATH", "storage/pdfs"))
SCHEDULE_HOUR: int = int(os.getenv("SCHEDULE_HOUR", "8"))

STORAGE_PATH.mkdir(parents=True, exist_ok=True)

REQUEST_TIMEOUT: int = 30
REQUEST_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
}

# Empresas monitoradas: nome → URL da central de resultados
COMPANIES: dict[str, str] = {
    "MRV":        "https://ri.mrv.com.br/informacoes-financeiras/central-de-resultados/",
    "Direcional": "https://ri.direcional.com.br/informacoes-financeiras/central-de-resultados/",
    "Cury":       "https://ri.cury.net/informacoes-aos-investidores/central-de-resultados/",
}

# Palavras-chave no texto do card que indicam documento de resultado operacional
PREVIEW_KEYWORDS: list[str] = [
    "prévia operacional",
    "previa operacional",
    "prévia de resultado",
    "previa de resultado",
    "release de resultado",
    "earnings release",
    "earning release",
    "apresentação de resultado",
    "apresentacao de resultado",
]

# Substrings que identificam URLs de arquivo da plataforma MZ Group
MZ_FILE_KEYWORDS: list[str] = [
    "api.mziq.com/mzfilemanager",
    "mzfilemanager",
]

# URLs rejeitadas mesmo que estejam dentro de um card relevante.
# Evita capturar vídeos, imagens, redes sociais e âncoras internas.
BLOCKED_URL_PATTERNS: list[str] = [
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "linkedin.com",
    "instagram.com",
    "javascript:",
    "mailto:",
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp",
    ".mp4", ".mov", ".avi",
]
