import os
import sqlite3
from typing import List, Optional

from contract import ConjunturaHabitacional

DB_PATH = os.environ.get("DB_PATH", "catalogo.db")

_METRIC_COLUMNS = [
    "empresa", "ano", "trimestre",
    "unidades_vendidas", "vgv_lancado", "vgv_vendido",
    "vso", "estoque_unidades", "receita_liquida",
]


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS processed_files (
                file_hash   TEXT PRIMARY KEY,
                source_url  TEXT,
                processed_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conjuntura (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa           TEXT NOT NULL,
                ano               INTEGER NOT NULL,
                trimestre         INTEGER NOT NULL,
                unidades_vendidas INTEGER,
                vgv_lancado       REAL,
                vgv_vendido       REAL,
                vso               REAL,
                estoque_unidades  INTEGER,
                receita_liquida   REAL,
                source_url        TEXT NOT NULL,
                file_hash         TEXT NOT NULL,
                data_extracao     TEXT NOT NULL
            )
            """
        )


def is_processed(file_hash: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM processed_files WHERE file_hash = ?", (file_hash,)
        ).fetchone()
        return row is not None


def save_registros(
    registros: List[ConjunturaHabitacional],
    file_hash: str,
    source_url: str,
    data_extracao: str,
) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO processed_files (file_hash, source_url) VALUES (?, ?)",
            (file_hash, source_url),
        )
        for reg in registros:
            data = reg.model_dump()
            values = [data[col] for col in _METRIC_COLUMNS]
            values += [source_url, file_hash, data_extracao]
            placeholders = ", ".join(["?"] * len(values))
            columns = ", ".join(_METRIC_COLUMNS + ["source_url", "file_hash", "data_extracao"])
            conn.execute(
                f"INSERT INTO conjuntura ({columns}) VALUES ({placeholders})",
                values,
            )


def query_conjuntura(
    empresa: Optional[str] = None,
    ano: Optional[int] = None,
    trimestre: Optional[int] = None,
) -> List[dict]:
    clauses = []
    params: list = []
    if empresa:
        clauses.append("LOWER(empresa) = LOWER(?)")
        params.append(empresa)
    if ano:
        clauses.append("ano = ?")
        params.append(ano)
    if trimestre:
        clauses.append("trimestre = ?")
        params.append(trimestre)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM conjuntura {where} ORDER BY ano DESC, trimestre DESC, empresa",
            params,
        ).fetchall()
        return [dict(row) for row in rows]
