"""Catálogo de Dados e Linhagem (camada obrigatória nº 3).

Responsabilidades:
  1. Idempotência: guardar a assinatura (SHA-256) de cada documento já processado,
     para que o pipeline NUNCA reenvie o mesmo PDF ao LLM (economia de tokens).
  2. Linhagem (data lineage): cada linha de métrica aponta para o documento de
     origem (hash) e, por ele, para a URL do PDF coletado na Central de Resultados.

Implementado em SQLite por ser zero-config e suficiente para o escopo; o esquema
é portável para Postgres sem mudança de modelagem.
"""
from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Iterable, Optional

from .config import SETTINGS
from .contracts import ConjunturaRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_hash      TEXT PRIMARY KEY,          -- SHA-256 do conteúdo do PDF (idempotência)
    empresa       TEXT,
    source_url    TEXT NOT NULL,             -- linhagem: onde o PDF foi coletado
    local_path    TEXT,
    discovered_at TEXT NOT NULL,
    processed_at  TEXT,
    status        TEXT NOT NULL DEFAULT 'discovered',  -- discovered|processed|failed
    n_records     INTEGER DEFAULT 0,
    llm_mode      TEXT,
    note          TEXT
);

CREATE TABLE IF NOT EXISTS records (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_hash                TEXT NOT NULL REFERENCES documents(doc_hash),
    empresa                 TEXT NOT NULL,
    ano                     INTEGER NOT NULL,
    trimestre               INTEGER NOT NULL,
    lancamentos_vgv_brl     REAL,
    lancamentos_unidades    INTEGER,
    vendas_liquidas_vgv_brl REAL,
    vendas_liquidas_unidades INTEGER,
    vendas_brutas_vgv_brl   REAL,
    distratos_vgv_brl       REAL,
    vso_percent             REAL,
    landbank_vgv_brl        REAL,
    confianca               REAL,
    campos_ausentes         TEXT,             -- CSV dos campos NULL
    observacoes             TEXT,
    created_at              TEXT NOT NULL,
    -- Modelagem temporal: um registro por empresa/trimestre/documento.
    UNIQUE(empresa, ano, trimestre, doc_hash)
);

CREATE INDEX IF NOT EXISTS idx_records_periodo ON records(empresa, ano, trimestre);
"""

# Colunas de métrica espelhadas do contrato (mantém catalog e contrato em sincronia).
_METRIC_COLUMNS = (
    "lancamentos_vgv_brl",
    "lancamentos_unidades",
    "vendas_liquidas_vgv_brl",
    "vendas_liquidas_unidades",
    "vendas_brutas_vgv_brl",
    "distratos_vgv_brl",
    "vso_percent",
    "landbank_vgv_brl",
)


def sha256_bytes(data: bytes) -> str:
    """Assinatura única usada para idempotência."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


class Catalog:
    """Acesso ao catálogo. Use como context manager ou chame close()."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        SETTINGS.ensure_dirs()
        self.db_path = Path(db_path or SETTINGS.catalog_path)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        with closing(self.conn.cursor()) as cur:
            cur.executescript(_SCHEMA)
        self.conn.commit()

    # -- contexto --------------------------------------------------------
    def __enter__(self) -> "Catalog":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    # -- idempotência ----------------------------------------------------
    def document_exists(self, doc_hash: str) -> bool:
        """True se este conteúdo de PDF já foi catalogado (evita reprocessar)."""
        row = self.conn.execute(
            "SELECT 1 FROM documents WHERE doc_hash = ?", (doc_hash,)
        ).fetchone()
        return row is not None

    def register_document(
        self,
        doc_hash: str,
        source_url: str,
        empresa: Optional[str],
        local_path: Optional[str],
        discovered_at: str,
    ) -> None:
        """Registra um documento recém-descoberto (status 'discovered')."""
        self.conn.execute(
            """INSERT OR IGNORE INTO documents
               (doc_hash, empresa, source_url, local_path, discovered_at, status)
               VALUES (?, ?, ?, ?, ?, 'discovered')""",
            (doc_hash, empresa, source_url, local_path, discovered_at),
        )
        self.conn.commit()

    def mark_failed(self, doc_hash: str, note: str, processed_at: str) -> None:
        self.conn.execute(
            "UPDATE documents SET status='failed', note=?, processed_at=? WHERE doc_hash=?",
            (note, processed_at, doc_hash),
        )
        self.conn.commit()

    # -- gravação de registros + linhagem -------------------------------
    def save_records(
        self,
        doc_hash: str,
        records: Iterable[ConjunturaRecord],
        processed_at: str,
        llm_mode: str,
    ) -> int:
        """Persiste os registros extraídos e fecha a linhagem com o documento."""
        n = 0
        for rec in records:
            m = rec.metricas
            self.conn.execute(
                f"""INSERT OR REPLACE INTO records
                   (doc_hash, empresa, ano, trimestre,
                    {", ".join(_METRIC_COLUMNS)},
                    confianca, campos_ausentes, observacoes, created_at)
                   VALUES (?, ?, ?, ?, {", ".join(["?"] * len(_METRIC_COLUMNS))}, ?, ?, ?, ?)""",
                (
                    doc_hash,
                    rec.empresa,
                    rec.ano,
                    rec.trimestre,
                    *[getattr(m, col) for col in _METRIC_COLUMNS],
                    rec.confianca,
                    ",".join(rec.campos_ausentes),
                    rec.observacoes,
                    processed_at,
                ),
            )
            n += 1
        self.conn.execute(
            "UPDATE documents SET status='processed', n_records=?, processed_at=?, llm_mode=? "
            "WHERE doc_hash=?",
            (n, processed_at, llm_mode, doc_hash),
        )
        self.conn.commit()
        return n

    # -- consultas (alimentam a API) ------------------------------------
    def query_conjuntura(
        self,
        empresa: Optional[str] = None,
        ano: Optional[int] = None,
        trimestre: Optional[int] = None,
    ) -> list[dict]:
        """Consulta as métricas com a LINHAGEM (source_url do PDF) embutida.

        Filtros opcionais por empresa/ano/trimestre — usados pela rota da API.
        """
        sql = [
            "SELECT r.*, d.source_url, d.local_path, d.processed_at AS doc_processed_at",
            "FROM records r JOIN documents d ON d.doc_hash = r.doc_hash",
            "WHERE 1=1",
        ]
        params: list = []
        if empresa:
            sql.append("AND lower(r.empresa) = lower(?)")
            params.append(empresa)
        if ano is not None:
            sql.append("AND r.ano = ?")
            params.append(ano)
        if trimestre is not None:
            sql.append("AND r.trimestre = ?")
            params.append(trimestre)
        sql.append("ORDER BY r.empresa, r.ano, r.trimestre")
        rows = self.conn.execute(" ".join(sql), params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def list_empresas(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT empresa FROM records ORDER BY empresa"
        ).fetchall()
        return [r["empresa"] for r in rows]

    def documents(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM documents ORDER BY discovered_at"
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        metricas = {col: d.pop(col) for col in _METRIC_COLUMNS}
        ausentes = d.pop("campos_ausentes") or ""
        return {
            "empresa": d["empresa"],
            "ano": d["ano"],
            "trimestre": d["trimestre"],
            "periodo": f"{d['trimestre']}T{d['ano']}",
            "metricas": metricas,
            "confianca": d["confianca"],
            "campos_ausentes": [c for c in ausentes.split(",") if c],
            "observacoes": d["observacoes"],
            # Linhagem: rastreabilidade até o PDF de origem.
            "linhagem": {
                "source_url": d["source_url"],
                "local_path": d["local_path"],
                "doc_hash": d["doc_hash"],
                "processed_at": d["doc_processed_at"],
            },
        }
