import hashlib
import requests
import os
from sqlalchemy.orm import Session
from src.core.models import Documento, Conjuntura, DocumentStatus
from src.processing.parser import extract_and_chunk_pdf
from src.processing.llm_client import extract_structured_data
from src.processing.schemas import ExtracaoConjuntura

def get_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()

def process_pdf_url(url: str, empresa: str, ano: int, trimestre: int, db: Session):
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        pdf_content = response.content
        file_hash = get_file_hash(pdf_content)
        
        doc_existente = db.query(Documento).filter(Documento.hash_arquivo == file_hash).first()
        if doc_existente and doc_existente.status == DocumentStatus.PROCESSED:
            print(f"[{empresa}] PDF já processado. Hash: {file_hash}")
            return "SKIPPED"
            
        novo_doc = doc_existente or Documento(
            hash_arquivo=file_hash, empresa=empresa, url_origem=url,
            trimestre=trimestre, ano=ano, status=DocumentStatus.PENDING
        )
        if not doc_existente:
            db.add(novo_doc)
            db.commit()
            db.refresh(novo_doc)
            
        temp_pdf_path = f"relatorio_temp_{novo_doc.id}.pdf"
        with open(temp_pdf_path, "wb") as f:
            f.write(pdf_content)
            
        texto_chunkado = extract_and_chunk_pdf(temp_pdf_path)
        dados = extract_structured_data(texto_chunkado, ExtracaoConjuntura)
        
        conjuntura = Conjuntura(
            documento_id=novo_doc.id,
            lancamentos_vgv=dados.lancamentos_vgv,
            vendas_liquidas=dados.vendas_liquidas,
            distratos=dados.distratos,
            vendas_contratadas=dados.vendas_contratadas,
            banco_terrenos=dados.banco_terrenos,
            unidades_lancadas=dados.unidades_lancadas,
            unidades_vendidas=dados.unidades_vendidas
        )
        db.add(conjuntura)
        novo_doc.status = DocumentStatus.PROCESSED
        db.commit()
        
        if os.path.exists(temp_pdf_path):
            os.remove(temp_pdf_path)
        return "PROCESSED"
        
    except Exception as e:
        if 'novo_doc' in locals():
            novo_doc.status = DocumentStatus.FAILED
            db.commit()
        raise e
