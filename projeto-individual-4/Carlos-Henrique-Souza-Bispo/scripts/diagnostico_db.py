from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from catalog.catalog_db import catalog_summary, get_session, init_db
from catalog.models import DadosOperacionaisDB


def diagnosticar() -> None:
    init_db()
    resumo = catalog_summary()
    print("=" * 60)
    print("CATALOGO DE DADOS - Status")
    print("=" * 60)
    for chave, valor in resumo.items():
        print(f"{chave:24s}: {valor}")

    with get_session() as session:
        dados = (
            session.query(DadosOperacionaisDB)
            .order_by(DadosOperacionaisDB.empresa, DadosOperacionaisDB.ano.desc(), DadosOperacionaisDB.trimestre.desc())
            .all()
        )
        if dados:
            print("\nDados por empresa:")
            for item in dados:
                print(
                    f"  {item.empresa:15s} {item.trimestre}T{item.ano} | "
                    f"Lanc: {item.lancamentos_unidades or 'N/A':>6} | "
                    f"Vend: {item.vendas_unidades or 'N/A':>6} | "
                    f"Conf: {item.confianca}"
                )


if __name__ == "__main__":
    diagnosticar()
