import fitz
from typing import List

def extract_and_chunk_pdf(pdf_path: str) -> str:
    """Implementa Semantic Chunking focado em palavras-chave do setor"""
    doc = fitz.open(pdf_path)
    keywords = ["lançamentos", "vendas", "vgv", "distratos", "land bank", "unidades", "prévia"]
    relevant_chunks = []
    
    for page_num in range(len(doc)):
        text = doc.load_page(page_num).get_text("text")
        text_lower = text.lower()
        if sum(1 for kw in keywords if kw in text_lower) >= 2:
            relevant_chunks.append(f"--- PÁGINA {page_num + 1} ---\n{text}")
            
    doc.close()
    
    if not relevant_chunks:
        doc = fitz.open(pdf_path)
        relevant_chunks = [doc.load_page(i).get_text("text") for i in range(min(5, len(doc)))]
        doc.close()

    return "\n\n".join(relevant_chunks)
