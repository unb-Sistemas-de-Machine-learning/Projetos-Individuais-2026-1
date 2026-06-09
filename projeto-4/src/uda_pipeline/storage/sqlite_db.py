from __future__ import annotations

import sqlite3
from pathlib import Path

from uda_pipeline.settings import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company TEXT NOT NULL,
    source_url TEXT NOT NULL,
    document_hash TEXT NOT NULL UNIQUE,
    published_year INTEGER,
    published_quarter INTEGER,
    pdf_path TEXT,
    extracted_text TEXT,
    extraction_status TEXT NOT NULL DEFAULT 'pending',
    processed_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS extracted_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_hash TEXT NOT NULL,
    company TEXT NOT NULL,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    metric_name TEXT NOT NULL,
    value REAL,
    unit TEXT,
    source_url TEXT NOT NULL,
    evidence TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(document_hash) REFERENCES documents(document_hash)
);

CREATE INDEX IF NOT EXISTS idx_extracted_metrics_lookup
    ON extracted_metrics(company, year, quarter);

CREATE TABLE IF NOT EXISTS discovery_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company TEXT NOT NULL,
    listing_url TEXT NOT NULL,
    pdf_url TEXT NOT NULL,
    document_hash TEXT,
    status TEXT NOT NULL,
    message TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def database_file() -> Path:
    return settings.database_path


def get_connection() -> sqlite3.Connection:
    database_file().parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_file())
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with get_connection() as connection:
        connection.executescript(SCHEMA)
