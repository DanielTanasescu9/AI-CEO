"""SQLite test store. Production target is PostgreSQL; this is NOT a substitute POC."""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
import sqlite3

SCHEMA = '''
CREATE TABLE IF NOT EXISTS budgets (
    project_id TEXT PRIMARY KEY,
    cap_micro_usd INTEGER NOT NULL CHECK(cap_micro_usd>=0),
    spent_micro_usd INTEGER NOT NULL DEFAULT 0 CHECK(spent_micro_usd>=0),
    held_micro_usd INTEGER NOT NULL DEFAULT 0 CHECK(held_micro_usd>=0)
);
CREATE TABLE IF NOT EXISTS reservations (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES budgets(project_id),
    amount_micro_usd INTEGER NOT NULL CHECK(amount_micro_usd>=0),
    final_micro_usd INTEGER,
    state TEXT NOT NULL CHECK(state IN ('held','settled','released','uncertain')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS actions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    connector TEXT NOT NULL,
    operation TEXT NOT NULL,
    payload TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    state TEXT NOT NULL,
    expires_at REAL NOT NULL,
    approved_at REAL,
    actor TEXT,
    receipt TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    objective TEXT NOT NULL,
    state TEXT NOT NULL,
    plan TEXT,
    report TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    data_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
'''

class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with self.connection() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        con = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        con.execute('PRAGMA busy_timeout=15000')
        con.execute('PRAGMA foreign_keys=ON')
        con.execute('PRAGMA journal_mode=WAL')
        try:
            yield con
        finally:
            con.close()

    @contextmanager
    def write(self):
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            try:
                yield con
                con.execute('COMMIT')
            except BaseException:
                con.execute('ROLLBACK')
                raise
