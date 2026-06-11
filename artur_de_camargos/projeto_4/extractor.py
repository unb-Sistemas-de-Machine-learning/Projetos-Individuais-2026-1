"""
extractor.py — Módulo UDA (Unstructured Data Analysis)
Lê PDFs de prévias operacionais e extrai dados via Ollama (local, gratuito).
"""
import hashlib
import json
import sqlite3
import fitz  # PyMuPDF
import ollama
from datetime import datetime
from pathlib import Path
from models import PreviewOperacional

DB_PATH = "data/catalogo.db"
PDF_DIR = "pdfs"
OLLAMA_MODEL = "llama3.2"  # troque por llama3.1, mistral, gemma2 etc se preferir


# ─── Banco de dados ────────────────────────────────────────────────────────────

def init_db():
    """Cria as tabelas se não existirem."""
    con = sqlite3.connect(DB_PATH)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS catalogo (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            hash      TEXT UNIQUE,
            arquivo   TEXT,
            fonte_url TEXT,
            empresa   TEXT,
            ano       INTEGER,
            trimestre INTEGER,
            processado_em TEXT
        );

        CREATE TABLE IF NOT EXISTS lancamentos (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            catalogo_id INTEGER REFERENCES catalogo(id),
            empresa   TEXT,
            ano       INTEGER,
            trimestre INTEGER,
            var_trimestre_anterior REAL,
            var_mesmo_trimestre_ano_anterior REAL,
            var_acumulado_9m_ano_anterior REAL,
            var_acumulado_9m_ano_atual REAL
        );

        CREATE TABLE IF NOT EXISTS vendas (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            catalogo_id INTEGER REFERENCES catalogo(id),
            empresa   TEXT,
            ano       INTEGER,
            trimestre INTEGER,
            var_trimestre_anterior REAL,
            var_mesmo_trimestre_ano_anterior REAL,
            var_acumulado_9m_ano_anterior REAL,
            var_acumulado_9m_ano_atual REAL
        );
    """)
    con.commit()
    con.close()


# ─── Hash / idempotência ───────────────────────────────────────────────────────

def calcular_hash(caminho_pdf: str) -> str:
    """SHA-256 do arquivo. Evita reprocessar o mesmo PDF."""
    h = hashlib.sha256()
    with open(caminho_pdf, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def ja_processado(hash_pdf: str) -> bool:
    con = sqlite3.connect(DB_PATH)
    row = con.execute("SELECT id FROM catalogo WHERE hash = ?", (hash_pdf,)).fetchone()
    con.close()
    return row is not None


# ─── Extração de texto do PDF ──────────────────────────────────────────────────

def extrair_texto(caminho_pdf: str) -> str:
    """Estratégia Full-Scan: extrai texto de todas as páginas via PyMuPDF."""
    doc = fitz.open(caminho_pdf)
    texto = ""
    for pagina in doc:
        texto += pagina.get_text()
    doc.close()
    return texto.strip()


# ─── LLM (Ollama — local) ─────────────────────────────────────────────────────

SYSTEM_PROMPT = """Você é um extrator de dados financeiros de prévias operacionais do setor habitacional brasileiro.

Dado o texto de um relatório/prévia operacional em PDF, extraia as variações percentuais de LANÇAMENTOS e VENDAS
por empresa para o trimestre reportado.

REGRAS OBRIGATÓRIAS:
1. Retorne APENAS JSON válido, sem markdown, sem texto antes ou depois.
2. Variações percentuais devem ser números (ex: -32 para -32%, 14 para +14%).
3. Se um valor não estiver presente, use null.
4. O campo "trimestre" deve ser o número do trimestre (1, 2, 3 ou 4).
5. O campo "ano" deve ser o ano completo (ex: 2025).
6. "empresa" deve ser o nome exato como aparece no documento.

Formato de saída (retorne SOMENTE este JSON, nada mais):
{
  "ano": 2025,
  "trimestre": 3,
  "empresas": [
    {
      "empresa": "MRV",
      "lancamentos": {
        "var_trimestre_anterior": -32,
        "var_mesmo_trimestre_ano_anterior": -19,
        "var_acumulado_9m_ano_anterior": 96,
        "var_acumulado_9m_ano_atual": 20
      },
      "vendas": {
        "var_trimestre_anterior": -12,
        "var_mesmo_trimestre_ano_anterior": -10,
        "var_acumulado_9m_ano_anterior": 9,
        "var_acumulado_9m_ano_atual": -5
      }
    }
  ]
}"""


def extrair_com_llm(texto: str) -> dict:
    """Chama o Ollama local para estruturar os dados do PDF."""
    resposta = ollama.chat(
        model=OLLAMA_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Extraia os dados deste relatório:\n\n{texto}"},
        ],
        format="json",   # força resposta JSON pura (suportado no Ollama >= 0.1.9)
    )
    raw = resposta["message"]["content"].strip()
    # Remove blocos markdown caso o modelo insista em colocar
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())


# ─── Persistência ──────────────────────────────────────────────────────────────

def salvar_no_banco(dados: dict, hash_pdf: str, arquivo: str, fonte_url: str = ""):
    """Valida com Pydantic e salva no SQLite."""
    ano = dados["ano"]
    trimestre = dados["trimestre"]

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    for emp_data in dados["empresas"]:
        preview = PreviewOperacional(
            empresa=emp_data["empresa"],
            ano=ano,
            trimestre=trimestre,
            lancamentos=emp_data.get("lancamentos"),
            vendas=emp_data.get("vendas"),
        )

        cur.execute("""
            INSERT OR IGNORE INTO catalogo (hash, arquivo, fonte_url, empresa, ano, trimestre, processado_em)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (hash_pdf, arquivo, fonte_url, preview.empresa, ano, trimestre,
              datetime.now().isoformat()))
        row = cur.execute("SELECT id FROM catalogo WHERE hash=? AND empresa=?",
                          (hash_pdf, preview.empresa)).fetchone()
        catalogo_id = row[0] if row else cur.lastrowid

        if preview.lancamentos:
            l = preview.lancamentos
            cur.execute("""
                INSERT INTO lancamentos
                (catalogo_id, empresa, ano, trimestre,
                 var_trimestre_anterior, var_mesmo_trimestre_ano_anterior,
                 var_acumulado_9m_ano_anterior, var_acumulado_9m_ano_atual)
                VALUES (?,?,?,?,?,?,?,?)
            """, (catalogo_id, preview.empresa, ano, trimestre,
                  l.var_trimestre_anterior, l.var_mesmo_trimestre_ano_anterior,
                  l.var_acumulado_9m_ano_anterior, l.var_acumulado_9m_ano_atual))

        if preview.vendas:
            v = preview.vendas
            cur.execute("""
                INSERT INTO vendas
                (catalogo_id, empresa, ano, trimestre,
                 var_trimestre_anterior, var_mesmo_trimestre_ano_anterior,
                 var_acumulado_9m_ano_anterior, var_acumulado_9m_ano_atual)
                VALUES (?,?,?,?,?,?,?,?)
            """, (catalogo_id, preview.empresa, ano, trimestre,
                  v.var_trimestre_anterior, v.var_mesmo_trimestre_ano_anterior,
                  v.var_acumulado_9m_ano_anterior, v.var_acumulado_9m_ano_atual))

    con.commit()
    con.close()
    print(f"✅ Dados de {arquivo} salvos com sucesso.")


# ─── Pipeline principal ────────────────────────────────────────────────────────

def processar_pdf(caminho_pdf: str, fonte_url: str = ""):
    """Fluxo completo: hash → extração → LLM → banco."""
    arquivo = Path(caminho_pdf).name
    print(f"\n📄 Processando: {arquivo}")

    hash_pdf = calcular_hash(caminho_pdf)

    if ja_processado(hash_pdf):
        print(f"⚠️  Já processado (hash={hash_pdf[:12]}…). Ignorando.")
        return

    texto = extrair_texto(caminho_pdf)
    if not texto:
        print("❌ Não foi possível extrair texto do PDF.")
        return

    print(f"🤖 Enviando para Ollama ({OLLAMA_MODEL})...")
    dados = extrair_com_llm(texto)

    salvar_no_banco(dados, hash_pdf, arquivo, fonte_url)


def varrer_pasta(pasta: str = PDF_DIR):
    """Varre a pasta de PDFs e processa os novos (pode ser chamado por cron)."""
    init_db()
    pdfs = list(Path(pasta).glob("*.pdf"))
    if not pdfs:
        print("Nenhum PDF encontrado na pasta.")
        return
    for pdf in pdfs:
        processar_pdf(str(pdf))


if __name__ == "__main__":
    varrer_pasta()
