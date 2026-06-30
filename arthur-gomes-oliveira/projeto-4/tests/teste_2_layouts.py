"""
Script de integração para demonstrar resiliência com 2 layouts diferentes.

Layout 1: Boletim de Conjuntura 2025 3T (tabela institucional do Ministério das Cidades)
Layout 2: Prévia operacional de construtora com formato diferente (via URL)

Uso:
    python -m tests.teste_2_layouts

Requer:
    - ANTHROPIC_API_KEY configurado no .env
    - PDF do Boletim disponível em projeto-individual-4/
"""
import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# garante que importações relativas funcionem ao rodar direto
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database.session import init_db, SessionLocal
from app.database import crud
from app.pipeline.pdf_parser import extrair_paginas, extrair_paginas_de_bytes
from app.pipeline.llm_extractor import extrair_dados
from app.pipeline.deduplicator import calcular_hash, ja_processado, registrar_no_catalogo
from app.pipeline.contracts import PreviewOperacional, ErroExtracao


PDF_LAYOUT1 = Path(__file__).parent.parent.parent.parent / "projeto-individual-4" / "exemplo_Boletim_Conjuntura_2025_3T.pdf"

# URL de prévia da MRV — trocar pelo link real da Central de Resultados do RI
PDF_LAYOUT2_URL = os.getenv("LAYOUT2_PDF_URL", "")


def processar_local(caminho_pdf: Path, empresa: str, db):
    print(f"\n{'='*60}")
    print(f"LAYOUT 1 — {empresa}: {caminho_pdf.name}")
    print(f"{'='*60}")

    with open(caminho_pdf, "rb") as f:
        pdf_bytes = f.read()

    hash_doc = calcular_hash(pdf_bytes)
    print(f"Hash SHA-256: {hash_doc[:16]}...")

    if ja_processado(hash_doc, db):
        print(">> Já processado anteriormente (idempotência OK)")
        return

    paginas = extrair_paginas(str(caminho_pdf))
    print(f"Páginas com dados: {len(paginas)}")

    resultado = extrair_dados(paginas, fonte_url=str(caminho_pdf), hash_documento=hash_doc)
    _imprimir_resultado(resultado, empresa, hash_doc, str(caminho_pdf), db)


def processar_url(url: str, empresa: str, db):
    import httpx

    print(f"\n{'='*60}")
    print(f"LAYOUT 2 — {empresa}: {url}")
    print(f"{'='*60}")

    try:
        response = httpx.get(url, follow_redirects=True, timeout=30)
        response.raise_for_status()
        pdf_bytes = response.content
    except Exception as e:
        print(f"Erro ao baixar PDF: {e}")
        return

    hash_doc = calcular_hash(pdf_bytes)
    print(f"Hash SHA-256: {hash_doc[:16]}...")

    if ja_processado(hash_doc, db):
        print(">> Já processado anteriormente (idempotência OK)")
        return

    paginas = extrair_paginas_de_bytes(pdf_bytes)
    print(f"Páginas com dados: {len(paginas)}")

    resultado = extrair_dados(paginas, fonte_url=url, hash_documento=hash_doc)
    _imprimir_resultado(resultado, empresa, hash_doc, url, db)


def _imprimir_resultado(resultado, empresa, hash_doc, url, db):
    if isinstance(resultado, ErroExtracao):
        print(f"ERRO — contrato rejeitou: {resultado.motivo}")
        registrar_no_catalogo(db, hash_doc, url, empresa, status="erro_validacao", erro_detalhe=resultado.json_bruto)
    else:
        print(f"OK — extração validada:")
        print(json.dumps(resultado.model_dump(), indent=2, ensure_ascii=False, default=str))
        crud.salvar_dado_operacional(db, resultado)
        registrar_no_catalogo(db, hash_doc, url, empresa, status="processado")


if __name__ == "__main__":
    init_db()
    db = SessionLocal()

    try:
        # Layout 1
        if PDF_LAYOUT1.exists():
            processar_local(PDF_LAYOUT1, "Boletim Conjuntura", db)
        else:
            print(f"AVISO: PDF de exemplo não encontrado em {PDF_LAYOUT1}")

        # Layout 2
        if PDF_LAYOUT2_URL:
            processar_url(PDF_LAYOUT2_URL, "MRV", db)
        else:
            print("\nAVISO: LAYOUT2_PDF_URL não configurado no .env")
            print("Configure a variável com a URL do PDF da MRV e rode novamente.")

        # resumo final
        total, dados = crud.consultar_dados(db)
        print(f"\n{'='*60}")
        print(f"RESUMO: {total} registro(s) no banco")
        print(f"{'='*60}")
        for d in dados:
            print(f"  - {d.empresa} {d.trimestre}{d.ano} | vendas={d.vendas_contratadas} | unidades={d.unidades_vendidas}")

    finally:
        db.close()
