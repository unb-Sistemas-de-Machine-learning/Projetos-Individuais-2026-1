import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RiSourceConfig:
    company: str
    listing_url: str


@dataclass(frozen=True)
class Settings:
    app_name: str = "UDA Pipeline"
    database_path: Path = Path("data") / "catalog.db"
    raw_pdf_dir: Path = Path("data") / "raw_pdfs"
    poll_interval_minutes: int = 1440
    max_pdfs_per_source: int = 5
    ri_sources: tuple[RiSourceConfig, ...] = ()


DEFAULT_RI_SOURCES: tuple[RiSourceConfig, ...] = (
    RiSourceConfig(
        company="MRV",
        listing_url="https://ri.mrv.com.br/informacoes-financeiras/central-de-resultados/",
    ),
    RiSourceConfig(
        company="Direcional",
        listing_url="https://ri.direcional.com.br/",
    ),
    RiSourceConfig(
        company="Tenda",
        listing_url="https://ri.tenda.com/pt",
    ),
    RiSourceConfig(
        company="Cury",
        listing_url="https://ri.cury.net/informacoes-aos-investidores/central-de-resultados/",
    ),
    RiSourceConfig(
        company="Pacaembu",
        listing_url="https://ri.pacaembu.com/informacoes-financeiras/central-de-resultados/",
    ),
)


def _load_ri_sources() -> tuple[RiSourceConfig, ...]:
    raw_sources = os.getenv("UDA_RI_SOURCES_JSON")
    if not raw_sources:
        return DEFAULT_RI_SOURCES
    parsed = json.loads(raw_sources)
    return tuple(RiSourceConfig(company=item["company"], listing_url=item["listing_url"]) for item in parsed)


def _load_poll_interval() -> int:
    raw_interval = os.getenv("UDA_POLL_INTERVAL_MINUTES")
    if not raw_interval:
        return 1440
    return max(15, int(raw_interval))


def _load_max_pdfs_per_source() -> int:
    raw_limit = os.getenv("UDA_MAX_PDFS_PER_SOURCE")
    if not raw_limit:
        return 5
    return max(1, int(raw_limit))


settings = Settings(
    database_path=Path(os.getenv("UDA_DATABASE_PATH", str(Path("data") / "catalog.db"))),
    raw_pdf_dir=Path(os.getenv("UDA_RAW_PDF_DIR", str(Path("data") / "raw_pdfs"))),
    poll_interval_minutes=_load_poll_interval(),
    max_pdfs_per_source=_load_max_pdfs_per_source(),
    ri_sources=_load_ri_sources(),
)
