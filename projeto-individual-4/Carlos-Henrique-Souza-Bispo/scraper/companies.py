from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Company:
    name: str
    ri_url: str
    pdf_keywords: tuple[str, ...]
    base_url: str


COMPANIES = [
    Company(
        name="MRV",
        ri_url="https://ri.mrv.com.br/",
        pdf_keywords=("previa operacional", "operational preview"),
        base_url="https://ri.mrv.com.br",
    ),
    Company(
        name="Cury",
        ri_url="https://ri.cury.net/informacoes-aos-investidores/central-de-resultados/",
        pdf_keywords=("previa operacional", "operational preview"),
        base_url="https://ri.cury.net",
    ),
    Company(
        name="Tenda",
        ri_url="https://ri.tenda.com/informacoes-financeiras/central-de-resultados",
        pdf_keywords=("previa operacional", "preview of operational results"),
        base_url="https://ri.tenda.com",
    ),
    Company(
        name="Plano&Plano",
        ri_url="https://ri.planoeplano.com.br/",
        pdf_keywords=("previa operacional", "operational preview"),
        base_url="https://ri.planoeplano.com.br",
    ),
    Company(
        name="Direcional",
        ri_url="https://ri.direcional.com.br/",
        pdf_keywords=("previa operacional", "operational preview"),
        base_url="https://ri.direcional.com.br",
    ),
    Company(
        name="Pacaembu",
        ri_url="https://ri.pacaembu.com/",
        pdf_keywords=("previa operacional", "operacional preview", "operational preview"),
        base_url="https://ri.pacaembu.com",
    ),
]
