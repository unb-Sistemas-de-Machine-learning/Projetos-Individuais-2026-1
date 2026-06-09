"""Catálogo de dados com linhagem completa em SQLite."""

import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
import logging

from models import ResultadoExtracao

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    hash_sha256         TEXT PRIMARY KEY,
    url                 TEXT NOT NULL,
    nome_arquivo        TEXT NOT NULL,
    empresa             TEXT NOT NULL,
    ano                 INTEGER NOT NULL,
    trimestre           TEXT NOT NULL,
    data_download       TEXT NOT NULL,
    data_processamento  TEXT,
    status              TEXT NOT NULL DEFAULT 'pendente',
    erro_mensagem       TEXT
);

CREATE TABLE IF NOT EXISTS metricas (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    empresa                     TEXT NOT NULL,
    ano                         INTEGER NOT NULL,
    trimestre                   TEXT NOT NULL,
    lancamentos_vgv_milhoes     REAL,
    lancamentos_unidades        INTEGER,
    vendas_vgv_milhoes          REAL,
    vendas_unidades             INTEGER,
    vso_percentual              REAL,
    estoque_vgv_milhoes         REAL,
    estoque_unidades            INTEGER,
    landbank_vgv_milhoes        REAL,
    entregas_unidades           INTEGER,
    receita_liquida_milhoes     REAL,
    margem_bruta_percentual     REAL,
    divida_liquida_milhoes      REAL,
    fonte_url                   TEXT,
    fonte_hash_sha256           TEXT REFERENCES documentos(hash_sha256),
    data_processamento          TEXT,
    nome_arquivo                TEXT,
    UNIQUE(empresa, ano, trimestre)
);
"""


class Catalogo:
    def __init__(self, caminho_db: str = "data/catalog.db"):
        self.caminho_db = caminho_db
        Path(caminho_db).parent.mkdir(parents=True, exist_ok=True)
        self._inicializar()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.caminho_db)
        conn.row_factory = sqlite3.Row
        return conn

    def _inicializar(self) -> None:
        with self._conn() as conn:
            conn.executescript(_SCHEMA)

    def ja_processado(self, hash_sha256: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM documentos WHERE hash_sha256 = ? AND status = 'processado'",
                (hash_sha256,),
            ).fetchone()
            return row is not None

    def registrar_documento(
        self,
        hash_sha256: str,
        url: str,
        nome_arquivo: str,
        empresa: str,
        ano: int,
        trimestre: str,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO documentos
                    (hash_sha256, url, nome_arquivo, empresa, ano, trimestre, data_download, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pendente')
                """,
                (
                    hash_sha256,
                    url,
                    nome_arquivo,
                    empresa,
                    ano,
                    trimestre,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def salvar_metricas(self, resultado: ResultadoExtracao) -> None:
        ts = (
            resultado.data_processamento.isoformat()
            if resultado.data_processamento
            else None
        )
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO metricas (
                    empresa, ano, trimestre,
                    lancamentos_vgv_milhoes, lancamentos_unidades,
                    vendas_vgv_milhoes, vendas_unidades,
                    vso_percentual,
                    estoque_vgv_milhoes, estoque_unidades,
                    landbank_vgv_milhoes, entregas_unidades,
                    receita_liquida_milhoes, margem_bruta_percentual,
                    divida_liquida_milhoes,
                    fonte_url, fonte_hash_sha256, data_processamento, nome_arquivo
                ) VALUES (
                    ?,?,?,  ?,?,  ?,?,  ?,  ?,?,  ?,?,  ?,?,  ?,  ?,?,?,?
                )
                ON CONFLICT(empresa, ano, trimestre) DO UPDATE SET
                    lancamentos_vgv_milhoes    = excluded.lancamentos_vgv_milhoes,
                    lancamentos_unidades       = excluded.lancamentos_unidades,
                    vendas_vgv_milhoes         = excluded.vendas_vgv_milhoes,
                    vendas_unidades            = excluded.vendas_unidades,
                    vso_percentual             = excluded.vso_percentual,
                    estoque_vgv_milhoes        = excluded.estoque_vgv_milhoes,
                    estoque_unidades           = excluded.estoque_unidades,
                    landbank_vgv_milhoes       = excluded.landbank_vgv_milhoes,
                    entregas_unidades          = excluded.entregas_unidades,
                    receita_liquida_milhoes    = excluded.receita_liquida_milhoes,
                    margem_bruta_percentual    = excluded.margem_bruta_percentual,
                    divida_liquida_milhoes     = excluded.divida_liquida_milhoes,
                    fonte_url                  = excluded.fonte_url,
                    fonte_hash_sha256          = excluded.fonte_hash_sha256,
                    data_processamento         = excluded.data_processamento,
                    nome_arquivo               = excluded.nome_arquivo
                """,
                (
                    resultado.empresa,
                    resultado.ano,
                    resultado.trimestre,
                    resultado.lancamentos_vgv_milhoes,
                    resultado.lancamentos_unidades,
                    resultado.vendas_vgv_milhoes,
                    resultado.vendas_unidades,
                    resultado.vso_percentual,
                    resultado.estoque_vgv_milhoes,
                    resultado.estoque_unidades,
                    resultado.landbank_vgv_milhoes,
                    resultado.entregas_unidades,
                    resultado.receita_liquida_milhoes,
                    resultado.margem_bruta_percentual,
                    resultado.divida_liquida_milhoes,
                    resultado.fonte_url,
                    resultado.fonte_hash_sha256,
                    ts,
                    resultado.nome_arquivo,
                ),
            )
            if resultado.fonte_hash_sha256:
                conn.execute(
                    """
                    UPDATE documentos
                    SET status = 'processado', data_processamento = ?
                    WHERE hash_sha256 = ?
                    """,
                    (datetime.now(timezone.utc).isoformat(), resultado.fonte_hash_sha256),
                )

    def marcar_erro(self, hash_sha256: str, erro: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE documentos SET status = 'erro', erro_mensagem = ? WHERE hash_sha256 = ?",
                (erro[:500], hash_sha256),
            )

    def consultar_metricas(
        self,
        empresa: Optional[str] = None,
        ano: Optional[int] = None,
        trimestre: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM metricas WHERE 1=1"
        params: list = []
        if empresa:
            query += " AND LOWER(empresa) = LOWER(?)"
            params.append(empresa)
        if ano:
            query += " AND ano = ?"
            params.append(ano)
        if trimestre:
            query += " AND trimestre = ?"
            params.append(trimestre)
        query += " ORDER BY empresa, ano, trimestre"

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def listar_documentos(self) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM documentos ORDER BY data_download DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def listar_empresas(self) -> List[str]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT DISTINCT empresa FROM metricas ORDER BY empresa"
            ).fetchall()
            return [r[0] for r in rows]
