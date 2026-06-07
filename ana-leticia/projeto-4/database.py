"""
database.py — Catálogo de Dados, Linhagem e Armazenamento
Gerencia SQLite com registro de origem (data lineage) para cada extração.
"""

import sqlite3
import hashlib
from datetime import datetime
from pathlib import Path

DB_PATH = Path("uda_pipeline.db")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Cria todas as tabelas caso não existam."""
    with get_conn() as conn:
        conn.executescript("""
        -- Catálogo de documentos processados (evita duplicidade)
        CREATE TABLE IF NOT EXISTS document_catalog (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            url         TEXT NOT NULL UNIQUE,
            file_hash   TEXT NOT NULL,           -- SHA-256 do PDF
            empresa     TEXT NOT NULL,
            ano         INTEGER NOT NULL,
            trimestre   TEXT NOT NULL,           -- ex: '3T25'
            tipo        TEXT NOT NULL,           -- 'previa_operacional' | 'resultado'
            processed_at TEXT NOT NULL,
            source_url  TEXT NOT NULL            -- URL original (linhagem)
        );

        -- Dados operacionais extraídos (lançamentos e vendas)
        CREATE TABLE IF NOT EXISTS operational_data (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id     INTEGER NOT NULL REFERENCES document_catalog(id),
            empresa         TEXT NOT NULL,
            ano             INTEGER NOT NULL,
            trimestre       TEXT NOT NULL,
            -- Lançamentos (R$ mil ou unidades conforme empresa)
            lancamentos_valor       REAL,
            lancamentos_unidades    INTEGER,
            -- Vendas contratadas
            vendas_valor            REAL,
            vendas_unidades         INTEGER,
            -- VSO (Velocidade de Vendas sobre Oferta)
            vso_percentual          REAL,
            -- Estoque
            estoque_valor           REAL,
            estoque_unidades        INTEGER,
            -- Landbank
            landbank_valor          REAL,
            -- Segmento predominante (MCMV, Alto Padrão, etc.)
            segmento                TEXT,
            -- Notas de extração
            extraction_notes        TEXT,
            -- LINHAGEM: qual arquivo originou este dado
            source_pdf_url          TEXT NOT NULL,
            extracted_at            TEXT NOT NULL
        );

        -- Log de execuções do scheduler
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at  TEXT NOT NULL,
            finished_at TEXT,
            docs_found  INTEGER DEFAULT 0,
            docs_new    INTEGER DEFAULT 0,
            docs_failed INTEGER DEFAULT 0,
            status      TEXT DEFAULT 'running'   -- 'running' | 'ok' | 'error'
        );
        """)


def sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_already_processed(file_hash: str) -> bool:
    """Verifica idempotência: retorna True se o hash já existe no catálogo."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM document_catalog WHERE file_hash = ?", (file_hash,)
        ).fetchone()
        return row is not None


def register_document(
    url: str,
    file_hash: str,
    empresa: str,
    ano: int,
    trimestre: str,
    tipo: str,
) -> int:
    """Registra documento no catálogo e retorna o ID gerado."""
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO document_catalog
               (url, file_hash, empresa, ano, trimestre, tipo, processed_at, source_url)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (url, file_hash, empresa, ano, trimestre, tipo,
             datetime.utcnow().isoformat(), url),
        )
        conn.commit()
        if cur.lastrowid:
            return cur.lastrowid
        # Se já existia (OR IGNORE), busca o id
        row = conn.execute(
            "SELECT id FROM document_catalog WHERE file_hash = ?", (file_hash,)
        ).fetchone()
        return row["id"]


def save_operational_data(document_id: int, data: dict, source_pdf_url: str):
    """Persiste os dados extraídos com linhagem completa."""
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO operational_data (
                document_id, empresa, ano, trimestre,
                lancamentos_valor, lancamentos_unidades,
                vendas_valor, vendas_unidades,
                vso_percentual, estoque_valor, estoque_unidades,
                landbank_valor, segmento, extraction_notes,
                source_pdf_url, extracted_at
            ) VALUES (
                :document_id, :empresa, :ano, :trimestre,
                :lancamentos_valor, :lancamentos_unidades,
                :vendas_valor, :vendas_unidades,
                :vso_percentual, :estoque_valor, :estoque_unidades,
                :landbank_valor, :segmento, :extraction_notes,
                :source_pdf_url, :extracted_at
            )""",
            {**data, "document_id": document_id, "source_pdf_url": source_pdf_url,
             "extracted_at": datetime.utcnow().isoformat()},
        )
        conn.commit()


def query_conjuntura(empresa: str | None, ano: int | None, trimestre: str | None) -> list[dict]:
    filters, params = [], []
    if empresa:
        filters.append("od.empresa = ?"); params.append(empresa.upper())
    if ano:
        filters.append("od.ano = ?"); params.append(ano)
    if trimestre:
        filters.append("od.trimestre = ?"); params.append(trimestre.upper())

    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    sql = f"""
        SELECT od.*, dc.source_url as pdf_url, dc.processed_at
        FROM operational_data od
        JOIN document_catalog dc ON od.document_id = dc.id
        {where}
        ORDER BY od.ano DESC, od.trimestre DESC, od.empresa
    """
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def log_run_start() -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO pipeline_runs (started_at) VALUES (?)",
            (datetime.utcnow().isoformat(),)
        )
        conn.commit()
        return cur.lastrowid


def log_run_finish(run_id: int, docs_found: int, docs_new: int, docs_failed: int, status: str):
    with get_conn() as conn:
        conn.execute(
            """UPDATE pipeline_runs
               SET finished_at=?, docs_found=?, docs_new=?, docs_failed=?, status=?
               WHERE id=?""",
            (datetime.utcnow().isoformat(), docs_found, docs_new, docs_failed, status, run_id)
        )
        conn.commit()
