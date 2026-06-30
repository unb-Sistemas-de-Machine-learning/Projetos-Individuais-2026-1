import os
import argparse
import glob
from datetime import datetime, timezone

from ingestion import calculate_file_hash, extract_text_from_pdf
from extraction import extract_metrics_with_gemini
from database import init_db, is_processed, save_registros


def processar_novo_relatorio(caminho_pdf: str, source_url: str):
    print(f"[{caminho_pdf}] Iniciando pipeline...")

    file_hash = calculate_file_hash(caminho_pdf)
    if is_processed(file_hash):
        print(f"[{caminho_pdf}] Arquivo ignorado - já computado no catálogo (Hash: {file_hash}).")
        return

    print(f"[{caminho_pdf}] Extraindo layout do arquivo via PyMuPDF...")
    texto_bruto = extract_text_from_pdf(caminho_pdf)

    print(f"[{caminho_pdf}] Interrogando LLM Gemini via Contrato Semântico...")
    registros = extract_metrics_with_gemini(texto_bruto)

    data_extracao = datetime.now(timezone.utc).isoformat()
    save_registros(registros, file_hash=file_hash, source_url=source_url, data_extracao=data_extracao)
    print(f"[{caminho_pdf}] Processamento Finalizado! {len(registros)} registro(s) armazenado(s) no catálogo.")
    for reg in registros:
        print(f"  -> {reg.model_dump_json()}")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline UDA - Ingestão de PDFs")
    parser.add_argument("--folder", type=str, help="Caminho da pasta contendo os PDFs para processamento em lote")
    parser.add_argument("--file", type=str, help="Caminho de um arquivo PDF específico para processamento")

    args = parser.parse_args()

    init_db()

    if args.folder:
        folder_path = args.folder
        print(f"Buscando PDFs na pasta: {folder_path}")
        pdf_files = glob.glob(os.path.join(folder_path, "*.pdf"))
        if not pdf_files:
            print("Nenhum arquivo PDF encontrado na pasta informada.")
        for pdf_path in pdf_files:
            processar_novo_relatorio(pdf_path, source_url=os.path.abspath(pdf_path))
    elif args.file:
        processar_novo_relatorio(args.file, source_url=os.path.abspath(args.file))
    else:
        print("Orquestrador pronto.")
        print("Dica: Use 'python main.py --folder <caminho>' ou 'python main.py --file <caminho>' para ingestão manual.")
