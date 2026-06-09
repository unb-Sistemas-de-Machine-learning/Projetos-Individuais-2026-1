import sys
import os

# Adiciona o diretório raiz ao PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.database import SessionLocal, Base, engine
from src.pipeline import process_pdf_url

Base.metadata.create_all(bind=engine)

if __name__ == "__main__":
    print("Iniciando varredura e ingestão (Polling)...")
    url = "https://ri.mrv.com.br/list/previa-operacional.pdf" # Mock URL
    db = SessionLocal()
    try:
        status = process_pdf_url(url, "MRV", 2026, 1, db)
        print(f"Pipeline finalizado. Status: {status}")
    except Exception as e:
        print(f"Erro: {e}")
    finally:
        db.close()
