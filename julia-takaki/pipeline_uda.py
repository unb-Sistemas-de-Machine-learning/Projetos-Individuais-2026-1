# pipeline_uda.py
import os
import sqlite3
import hashlib
import fitz  # PyMuPDF
import instructor
from groq import Groq
from datetime import datetime
from schema import MetricaHabitacional
from dotenv import load_dotenv

load_dotenv() # Carrega variáveis de ambiente do arquivo .env

# Inicialização do cliente Instructor para validação rigorosa
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
client = instructor.from_groq(Groq(api_key=GROQ_API_KEY))

def calcular_hash_arquivo(pdf_path: str) -> str:
    """Calcula o hash SHA-256 real do arquivo para garantir idempotência."""
    hasher = hashlib.sha256()
    with open(pdf_path, 'rb') as f:
        buf = f.read()
        hasher.update(buf)
    return hasher.hexdigest()

def extrair_texto_completo_pdf(pdf_path: str) -> str:
    """Extrai todo o conteúdo textual do PDF (Abordagem Full-Scan)."""
    texto = ""
    with fitz.open(pdf_path) as doc:
        for pagina in doc:
            texto += pagina.get_text()
    return texto

def db_inicializar():
    """Cria a tabela no SQLite caso ela não exista."""
    conn = sqlite3.connect('dados_uda.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS metricas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa TEXT,
            ano INTEGER,
            trimestre INTEGER,
            unidades_vendidas INTEGER,
            unidades_lancadas INTEGER,
            receita_liquida FLOAT,
            estoque_liquido INTEGER,
            m2_vendido FLOAT,
            pdf_hash TEXT UNIQUE,
            pdf_url TEXT,
            data_processamento TEXT
        )
    ''')
    conn.commit()
    conn.close()

def db_hash_ja_existe(pdf_hash: str) -> bool:
    """Verifica se o hash do documento já consta no catálogo do banco."""
    conn = sqlite3.connect('dados_uda.db')
    cursor = conn.cursor()
    cursor.execute('SELECT 1 FROM metricas WHERE pdf_hash = ?', (pdf_hash,))
    existe = cursor.fetchone() is not None
    conn.close()
    return existe

def db_salvar_metrica(metrica: MetricaHabitacional):
    """Salva os dados validados pelo Pydantic no banco relacional."""
    conn = sqlite3.connect('dados_uda.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT OR IGNORE INTO metricas 
            (empresa, ano, trimestre, unidades_vendidas, unidades_lancadas, 
             receita_liquida, estoque_liquido, m2_vendido, pdf_hash, pdf_url, data_processamento)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            metrica.empresa, metrica.ano, metrica.trimestre,
            metrica.unidades_vendidas, metrica.unidades_lancadas,
            metrica.receita_liquida, metrica.estoque_liquido,
            metrica.m2_vendido, metrica.pdf_hash, metrica.pdf_url,
            metrica.data_processamento.isoformat()
        ))
        conn.commit()
    except Exception as e:
        print(f"Erro ao persistir dados: {e}")
    finally:
        conn.close()

def processar_previa_operacional(pdf_path: str, empresa: str, ano: int, trimestre: int, pdf_url: str):
    """Executa o pipeline UDA completo de ponta a ponta."""
    print(f"Iniciando processamento do documento da {empresa} ({ano}/{trimestre}T)...")
    
    # 1. Idempotência (Garantia de não reprocessar o mesmo arquivo)
    pdf_hash = calcular_hash_arquivo(pdf_path)
    if db_hash_ja_existe(pdf_hash):
        print(f"⚠️ Arquivo já processado anteriormente (Hash: {pdf_hash}). Operação abortada.")
        return

    # 2. Parsing (Extração do texto bruto)
    texto_documento = extrair_texto_completo_pdf(pdf_path)
    if not texto_documento.strip():
        print("Falha crítica: O PDF não possui texto extraível ou é uma imagem pura.")
        return

    # 3. Extração Semântica com LLM (Blindagem e Contrato)
    prompt_sistema = (
        "Você é um engenheiro de dados sênior atuando no Ministério das Cidades. "
        "Sua missão é extrair indicadores de relatórios corporativos do setor habitacional. "
        "REGRAS CRÍTICAS:\n"
        "1. Capture números absolutos quando disponíveis (ex: '1.200 unidades vendidas' → salve 1200).\n"
        "2. Capture também variações percentuais quando forem os únicos dados disponíveis (ex: '+27%' → salve 27.0).\n"
        "3. Se um indicador não estiver explícito no texto ou em tabelas, retorne null. Não tente deduzir.\n"
        "4. Ignore adjetivos ou dados de marketing."
    )

    try:
        resultado_llm = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            response_model=MetricaHabitacional,
            messages=[
                {"role": "system", "content": prompt_sistema},
                {"role": "user", "content": f"Documento: {empresa} - {trimestre}T{ano}\n\nTexto Extraído:\n{texto_documento}"}
            ],
            temperature=0.0  # Temperatura zero garante determinismo (sem alucinações)
        )

        # Injeção manual dos metadados de controle e linhagem
        resultado_llm.empresa = empresa
        resultado_llm.ano = ano
        resultado_llm.trimestre = trimestre
        resultado_llm.pdf_hash = pdf_hash
        resultado_llm.pdf_url = pdf_url
        resultado_llm.data_processamento = datetime.now()

        # 4. Salvamento dos dados limpos
        db_salvar_metrica(resultado_llm)
        print(f"Sucesso! Dados integrados ao catálogo com linhagem garantida.")

    except Exception as e:
        print(f"Erro na chamada ou validação do modelo: {e}")

if __name__ == "__main__":
    db_inicializar()
    # Para testar localmente, descomentar a linha abaixo após colocar o PDF na pasta:
    # processar_previa_operacional("pdfs/exemplo.pdf", "MRV", 2025, 3, "https://mrv.com.br/ri/previa")