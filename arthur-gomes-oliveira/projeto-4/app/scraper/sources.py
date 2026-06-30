from dataclasses import dataclass


@dataclass
class FonteRI:
    empresa: str
    url_resultados: str
    # seletor CSS que aponta para os links de PDF na página de resultados
    seletor_links: str
    # texto que deve aparecer no href ou no texto do link para ser considerado uma prévia operacional
    palavras_chave: list[str]


FONTES: list[FonteRI] = [
    FonteRI(
        empresa="MRV",
        url_resultados="https://ri.mrv.com.br/listResultados",
        seletor_links="a[href$='.pdf']",
        palavras_chave=["prévia", "previa", "operacional", "resultado"],
    ),
    FonteRI(
        empresa="Direcional",
        url_resultados="https://ri.direcional.com.br/resultados-e-comunicados",
        seletor_links="a[href$='.pdf']",
        palavras_chave=["prévia", "previa", "operacional", "resultado"],
    ),
    FonteRI(
        empresa="Cury",
        url_resultados="https://ri.cury.com.br/resultados",
        seletor_links="a[href$='.pdf']",
        palavras_chave=["prévia", "previa", "operacional", "resultado"],
    ),
    FonteRI(
        empresa="Tenda",
        url_resultados="https://ri.construtora-tenda.com.br/resultados",
        seletor_links="a[href$='.pdf']",
        palavras_chave=["prévia", "previa", "operacional", "resultado"],
    ),
]
