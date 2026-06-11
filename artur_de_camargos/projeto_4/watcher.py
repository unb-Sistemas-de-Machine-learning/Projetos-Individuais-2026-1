"""
watcher.py — Gatilho de Ingestão (Polling)
Varre as pastas de PDFs a cada intervalo definido.
Pode ser rodado como serviço ou agendado via cron.

Uso: python watcher.py
Cron (a cada 6h): 0 */6 * * * cd /caminho/projeto4 && python watcher.py >> watcher.log 2>&1
"""
import time
import os
from extractor import varrer_pasta, init_db

INTERVALO_SEGUNDOS = 60 * 60 * 6  # 6 horas (ajuste conforme necessário)
PDF_DIR = "pdfs"


def main():
    print("🔍 Watcher iniciado. Pressione Ctrl+C para parar.")
    init_db()
    while True:
        print(f"\n⏱  Varrendo pasta '{PDF_DIR}'...")
        varrer_pasta(PDF_DIR)
        print(f"💤 Aguardando {INTERVALO_SEGUNDOS // 3600}h para próxima varredura...")
        time.sleep(INTERVALO_SEGUNDOS)


if __name__ == "__main__":
    main()
